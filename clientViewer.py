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
    frame_received = Signal(QImage)
    chat_received = Signal(str, str, str)
    system_message = Signal(str)
    viewer_count_changed = Signal(int)

    def __init__(self):
        super().__init__()
        self._loop = None
        self._stop_event = None
        self._ws = None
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

    def send_chat(self, user: str, text: str):
        if self._loop and self._ws and not self._ws.closed:
            asyncio.run_coroutine_threadsafe(
                self._ws.send_json({"type": "chat", "user": user, "text": text}),
                self._loop,
            )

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
                ).copy()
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
                    self._ws = ws
                    await self._send_offer(pc, ws)

                    async def listen_ws():
                        async for msg in ws:
                            if msg.type != WSMsgType.TEXT:
                                continue
                            data = json.loads(msg.data)
                            msg_type = data.get("type")

                            if msg_type == "answer":
                                await pc.setRemoteDescription(
                                    RTCSessionDescription(
                                        sdp=data["sdp"], type=data["type"]
                                    )
                                )
                                print("Conexión WebRTC establecida.")
                            elif msg_type == "renegotiate" and self.role == "viewer":
                                    print(
                                        "Emisor detectado. Renegociando conexión...")
                                    await self._send_offer(pc, ws)
                            elif msg_type == "chat":
                                self.chat_received.emit(
                                    data.get("user", "Anonimo"),
                                    data.get("text", ""),
                                    data.get("role", "viewer"),
                                )
                            elif msg_type == "stats":
                                self.viewer_count_changed.emit(data.get("viewers", 0))
                            elif msg_type == "system":
                                self.system_message.emit(data.get("text", ""))
                            
                    ws_task = asyncio.create_task(listen_ws())
                    stop_task = asyncio.create_task(self._stop_event.wait())
                    await asyncio.wait(
                        [ws_task, stop_task], return_when=asyncio.FIRST_COMPLETED
                    )
                    ws_task.cancel()
                    stop_task.cancel()
        finally:
            self._ws = None
            for t in tasks:
                t.cancel()
            await pc.close()


class MainWindow(QMainWindow, Ui_MainWindow):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.setupUi(self)
        self.setWindowTitle(self.windowTitle() + " [Receptor]")
        self.inputUser.setText("Espectador")

        # Ocultar controles de efectos en el receptor
        self.effectsGroup.setVisible(False)

        # Ocultar y deshabilitar todos los controles de efectos en el receptor
        if hasattr(self, "effectsGroup"):
            self.effectsGroup.setVisible(False)
            self.effectsGroup.setEnabled(False)
        else:
            for nombre in (
                "btnGlasses",
                "btnMustach",
                "btnBeer",
                "btnPeace",
                "btnLike",
                "btnWave",
                "btnRock",
                "btnIdea",
            ):
                btn = getattr(self, nombre, None)
                if btn is not None:
                    btn.setVisible(False)
                    btn.setEnabled(False)

        self.worker = WebRTCThread()
        self.worker.frame_received.connect(self.updateImage)
        self.worker.chat_received.connect(self.appendChat)
        self.worker.system_message.connect(self.appendSystem)
        self.worker.viewer_count_changed.connect(
            lambda n: self.lblViewers.setText(f"Espectadores conectados: {n}")
        )

        self.btnSend.clicked.connect(self.sendChat)
        self.inputMsg.returnPressed.connect(self.sendChat)

        self.worker.start()

    def sendChat(self):
        text = self.inputMsg.text().strip()
        user = self.inputUser.text().strip() or "Espectador"
        if text:
            self.worker.send_chat(user, text)
            self.inputMsg.clear()

    def appendChat(self, user: str, text: str, role: str):
        color = "#d32f2f" if role == "sender" else "#1565c0"
        self.txtChat.append(f'<b style="color:{color};">{user}:</b> {text}')

    def appendSystem(self, text: str):
        self.txtChat.append(f'<i style="color:#666;">[Sistema] {text}</i>')

    def updateImage(self, img):
        pixmap = QPixmap.fromImage(img)
        scaled = pixmap.scaled(
            self.lbl_image.size(),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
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
