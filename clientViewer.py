from PySide6 import QtWidgets
from PySide6.QtCore import QThread, Signal, Qt
from PySide6.QtWidgets import QMainWindow
from PySide6.QtGui import QImage, QPixmap
from vastream_ui import Ui_MainWindow
from aiohttp import ClientSession, WSMsgType
from aiortc import RTCPeerConnection, RTCSessionDescription
from av import AudioResampler
import cv2
import numpy as np
import sounddevice as sd
import asyncio
import json
import queue
import sys

HOST = "3.146.156.163"
PORT = "3010"
SERVER_WS_URL = f"ws://{HOST}:{PORT}/ws"


class WebRTCThread(QThread):
    frame_received = Signal(np.ndarray)

    def __init__(self):
        super().__init__()
        self._loop = None
        self._stop_event = None
        self.role = "viewer"

    def run(self):
        self._loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self._loop)
        self._stop_event = asyncio.Event()
        try:
            self._loop.run_until_complete(self._main_loop())
        except Exception as e:
            print(f"Error: {e}")
        finally:
            self._loop.close()

    def stop(self):
        if self._loop and self._stop_event:
            self._loop.call_soon_threadsafe(self._stop_event.set)

    async def _send_offer(self, pc, ws):
        offer = await pc.createOffer()
        await pc.setLocalDescription(offer)
        await ws.send_json(
            {
                "type": pc.localDescription.type,
                "sdp": pc.localDescription.sdp,
                "role": "viewer",
            }
        )

    async def _play_video(self, track):
        while not self._stop_event.is_set():
            try:
                frame = await track.recv()
                img = frame.to_ndarray(format="bgr24")
                """Convert from an opencv image to QPixmap"""
                rgb_image = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
                h, w, ch = rgb_image.shape
                bytes_per_line = ch * w
                converted_image = QImage(
                    rgb_image.data, w, h, bytes_per_line, QImage.Format.Format_RGB888
                )
                self.frame_received.emit(converted_image)  # emite a la gui
            except Exception:
                break

    async def _play_audio(self, track):
        sample_rate = 48000
        blocksize = 960
        resampler = AudioResampler(
            format="s16", layout="mono", rate=sample_rate)
        audio_buffer = queue.Queue(maxsize=6)

        def audio_callback(outdata, frames, time_info, status):
            try:
                data = audio_buffer.get_nowait()
                n = min(len(data), len(outdata))
                outdata[:n] = data[:n]
                if n < len(outdata):
                    outdata[n:] = 0
            except queue.Empty:
                outdata.fill(0)

        with sd.OutputStream(
            samplerate=sample_rate,
            channels=1,
            dtype="int16",
            blocksize=blocksize,
            latency=0.04,
            callback=audio_callback,
        ):
            while not self._stop_event.is_set():
                try:
                    frame = await track.recv()
                    for r_frame in resampler.resample(frame):
                        audio_data = r_frame.to_ndarray().T
                        if audio_buffer.full():
                            try:
                                audio_buffer.get_nowait()
                            except queue.Empty:
                                pass
                        audio_buffer.put_nowait(audio_data)
                except Exception:
                    break

    async def _main_loop(self):
        pc = RTCPeerConnection()
        tasks = []

        pc.addTransceiver("video", direction="recvonly")
        pc.addTransceiver("audio", direction="recvonly")

        @pc.on("track")
        def on_track(track):
            if track.kind == "video":
                tasks.append(asyncio.create_task(self._play_video(track)))
            elif track.kind == "audio":
                tasks.append(asyncio.create_task(self._play_audio(track)))

        try:
            async with ClientSession() as session:
                async with session.ws_connect(SERVER_WS_URL) as ws:
                    await self._send_offer(pc, ws)

                    async def listen_ws():
                        async for msg in ws:
                            if msg.type == WSMsgType.TEXT:
                                data = json.loads(msg.data)
                                if data["type"] == "answer":
                                    await pc.setRemoteDescription(
                                        RTCSessionDescription(
                                            sdp=data["sdp"], type=data["type"]
                                        )
                                    )
                                    print("Conexión WebRTC establecida.")
                                elif data["type"] == "renegotiate" and self.role == "viewer":
                                    print(
                                        "Emisor detectado. Renegociando conexión...")
                                    await self._send_offer(pc, ws)

                    ws_task = asyncio.create_task(listen_ws())
                    stop_wait_task = asyncio.create_task(
                        self._stop_event.wait())
                    await asyncio.wait([ws_task, stop_wait_task], return_when=asyncio.FIRST_COMPLETED)
                    ws_task.cancel()
                    stop_wait_task.cancel()
        finally:
            for t in tasks:
                t.cancel()
            await pc.close()


class MainWindow(QMainWindow, Ui_MainWindow):
    def __init__(self, *args, **kwargs):
        QMainWindow.__init__(self, *args, **kwargs)
        self.setupUi(self)
        self.title_prefix = self.windowTitle()
        self.setWindowTitle(self.title_prefix + " [Receptor]")
        self.worker = None

        self.btnGlasses.setVisible(False)
        self.btnMustach.setVisible(False)

        # inicia el worker
        self.worker = WebRTCThread()
        self.worker.frame_received.connect(self.updateImage)
        self.worker.start()

    def updateImage(self, img):
        pixmap = QPixmap.fromImage(img)
        scaled = pixmap.scaled(
            self.lbl_image.size(), Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
        self.lbl_image.setPixmap(scaled)

    def closeEvent(self, event):
        if self.worker and self.worker.isRunning():
            self.worker.stop()
            self.worker.wait(2000)
        event.accept()


if __name__ == "__main__":
    app = QtWidgets.QApplication(sys.argv)
    window = MainWindow()
    window.show()
    sys.exit(app.exec())
