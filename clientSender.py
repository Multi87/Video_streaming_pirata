from PySide6 import QtWidgets
from PySide6.QtCore import QThread, Signal, Qt
from PySide6.QtWidgets import QMainWindow
from PySide6.QtGui import QImage, QPixmap
from vastream_ui import Ui_MainWindow
from aiohttp import ClientSession, WSMsgType
from aiortc import MediaStreamTrack, RTCPeerConnection, RTCSessionDescription, VideoStreamTrack
from av import AudioFrame, VideoFrame
import cv2
import numpy as np
import sounddevice as sd
import asyncio
import fractions
import json
import sys

import mediapipe as mp


HOST = "3.146.156.163"
PORT = "3010"
SERVER_WS_URL = f"ws://{HOST}:{PORT}/ws"
DEBUG = True
CNN = True


class WebRTCThread(QThread):
    frame_received = Signal(np.ndarray)
    disconnected = Signal()

    def __init__(self, camera_index: int = 0):
        super().__init__()
        self.camera_index = camera_index
        self._loop = None
        self._stop_event = None
        self.role = "sender"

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
                "role": "sender",
            }
        )

    def _play_video(self, frame):
        try:
            """Convert from an opencv image to QPixmap"""
            rgb_image = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            h, w, ch = rgb_image.shape
            bytes_per_line = ch * w
            converted_image = QImage(
                rgb_image.data, w, h, bytes_per_line, QImage.Format.Format_RGB888
            )
            self.frame_received.emit(converted_image)  # emite a la gui
        except Exception as e:
            print(e)

    def showMustache(self, value: bool):
        self.video_track.showMustache = value

    def showGlasses(self, value: bool):
        self.video_track.showGlasses = value

    async def _main_loop(self):
        pc = RTCPeerConnection()
        local_tracks = []

        self.video_track = OpenCVVideoTrack(
            self.camera_index, self._play_video)
        self.audio_track = MicrophoneAudioTrack()
        local_tracks.extend([self.video_track, self.audio_track])
        pc.addTrack(self.video_track)
        pc.addTrack(self.audio_track)

        try:
            async with ClientSession() as session:
                async with session.ws_connect(SERVER_WS_URL) as ws:
                    await self._send_offer(pc, ws)
                    print(f"Conectado como 'emisor'. Esperando señalización...")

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

                    ws_task = asyncio.create_task(listen_ws())
                    stop_wait_task = asyncio.create_task(
                        self._stop_event.wait())
                    await asyncio.wait([ws_task, stop_wait_task], return_when=asyncio.FIRST_COMPLETED)
                    ws_task.cancel()
                    stop_wait_task.cancel()
        finally:
            for t in local_tracks:
                t.stop()
            await pc.close()


class OpenCVVideoTrack(VideoStreamTrack):
    kind = "video"

    def __init__(self, camera_index=0, preview_callback=None):
        super().__init__()
        self.cap = cv2.VideoCapture(camera_index)
        self.preview_callback = preview_callback
        self.showGlasses = False
        self.showMustache = False
        self.mustache = cv2.imread("imgs/mustache.png", cv2.IMREAD_UNCHANGED)
        self.glasses = cv2.imread("imgs/lentes.png", cv2.IMREAD_UNCHANGED)
        if not CNN:
            self.clasificador = cv2.CascadeClassifier(
                "haarcascades/haarcascade_frontalface_alt2.xml"
            )

    async def recv(self):
        pts, time_base = await self.next_timestamp()
        ret, frame = await asyncio.to_thread(self.cap.read)
        if not ret:
            raise Exception("Error al leer frame de la camara")

        ## Procesamiento de imagen ##
        if CNN:
            mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=frame)
            face_detector_result = detector.detect(mp_image)

            for detection in face_detector_result.detections:
                # Draw bounding_box
                bbox = detection.bounding_box

                w = bbox.width
                h = bbox.height
                x = bbox.origin_x
                y = bbox.origin_y
                
                if DEBUG:
                    cv2.rectangle(frame, (x, y), (x+w, y+h), (0, 255, 0), 2)

                if self.showGlasses:
                    tmp = cv2.resize(
                        self.glasses, (w, int(h * 0.2)))
                    self.add_transparent_image(
                        frame, tmp, x, y + int(h * 0.1))

                if self.showMustache:
                    tmp = cv2.resize(
                        self.mustache, (int(w * 0.8), int(h * 0.2))
                    )
                    self.add_transparent_image(
                        frame, tmp, x +
                        int(w * 0.1), y + int(h * 0.55)
                    )
        else:
            faces = self.clasificador.detectMultiScale(frame, 1.3, 5)
            for x, y, w, h in faces:
                if DEBUG:
                    cv2.rectangle(frame, (x, y), (x+w, y+h), (0, 255, 0), 2)
                    
                if self.showGlasses:
                    tmp = cv2.resize(self.glasses, (w, int(h * 0.2)))
                    self.add_transparent_image(frame, tmp, x, y + int(h * 0.3))

                if self.showMustache:
                    tmp = cv2.resize(
                        self.mustache, (int(w * 0.8), int(h * 0.2))
                    )
                    self.add_transparent_image(
                        frame, tmp, x + int(w * 0.1), y + int(h * 0.65)
                    )


        self.preview_callback(frame)

        video_frame = VideoFrame.from_ndarray(frame, format="bgr24")
        video_frame.pts = pts
        video_frame.time_base = time_base
        return video_frame

    def stop(self):
        super().stop()
        if self.cap.isOpened():
            self.cap.release()

    def add_transparent_image(
        self, background, foreground, x_offset=None, y_offset=None
    ):
        """
        https://stackoverflow.com/questions/40895785/using-opencv-to-overlay-transparent-image-onto-another-image
        """
        bg_h, bg_w, _ = background.shape
        fg_h, fg_w, _ = foreground.shape

        if x_offset is None:
            x_offset = (bg_w - fg_w) // 2
        if y_offset is None:
            y_offset = (bg_h - fg_h) // 2

        w = min(fg_w, bg_w, fg_w + x_offset, bg_w - x_offset)
        h = min(fg_h, bg_h, fg_h + y_offset, bg_h - y_offset)

        if w < 1 or h < 1:
            return

        bg_x = max(0, x_offset)
        bg_y = max(0, y_offset)
        fg_x = max(0, x_offset * -1)
        fg_y = max(0, y_offset * -1)
        foreground = foreground[fg_y: fg_y + h, fg_x: fg_x + w]
        background_subsection = background[bg_y: bg_y + h, bg_x: bg_x + w]

        foreground_colors = foreground[:, :, :3]
        alpha_channel = foreground[:, :, 3] / 255  # 0-255 => 0.0-1.0

        alpha_mask = np.dstack((alpha_channel, alpha_channel, alpha_channel))

        composite = (
            background_subsection * (1 - alpha_mask) +
            foreground_colors * alpha_mask
        )

        background[bg_y: bg_y + h, bg_x: bg_x + w] = composite


class MicrophoneAudioTrack(MediaStreamTrack):
    kind = "audio"

    def __init__(self, sample_rate=48000, samples_per_frame=960):
        super().__init__()
        self.sample_rate = sample_rate
        self.samples_per_frame = samples_per_frame
        self.pts = 0
        self.queue = asyncio.Queue(maxsize=6)
        self.loop = asyncio.get_running_loop()

        self.stream = sd.InputStream(
            samplerate=self.sample_rate,
            channels=1,
            dtype="int16",
            blocksize=self.samples_per_frame,
            latency=0.04,
            callback=self._callback,
        )
        self.stream.start()

    def _callback(self, indata, frames, time_info, status):
        def _put():
            if self.queue.full():
                try:
                    self.queue.get_nowait()
                except asyncio.QueueEmpty:
                    pass
            self.queue.put_nowait(indata.copy())

        self.loop.call_soon_threadsafe(_put)

    async def recv(self):
        data = await self.queue.get()
        audio_data = np.transpose(data)
        frame = AudioFrame.from_ndarray(
            audio_data, format="s16", layout="mono")
        frame.sample_rate = self.sample_rate
        frame.pts = self.pts
        frame.time_base = fractions.Fraction(1, self.sample_rate)
        self.pts += frame.samples
        return frame

    def stop(self):
        super().stop()
        self.stream.stop()
        self.stream.close()


class MainWindow(QMainWindow, Ui_MainWindow):
    def __init__(self, *args, **kwargs):
        QMainWindow.__init__(self, *args, **kwargs)
        self.setupUi(self)
        self.title_prefix = self.windowTitle()
        self.setWindowTitle(self.title_prefix + " [Emisor]")
        self.worker = None
        self.mustache = False
        self.glasses = False

        # Eventos de los botones
        self.btnMustach.clicked.connect(self.addMustache)
        self.btnGlasses.clicked.connect(self.addGlasses)

        # inicia el worker
        self.worker = WebRTCThread(0)  # id de la cam
        self.worker.frame_received.connect(self.updateImage)
        self.worker.start()

    def closeEvent(self, event):
        if self.worker and self.worker.isRunning():
            self.worker.stop()
            self.worker.wait(2000)
        event.accept()

    def addMustache(self):
        self.mustache = not self.mustache
        self.worker.showMustache(self.mustache)

    def addGlasses(self):
        self.glasses = not self.glasses
        self.worker.showGlasses(self.glasses)

    def updateImage(self, img):
        pixmap = QPixmap.fromImage(img)
        scaled = pixmap.scaled(
            self.lbl_image.size(), Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
        self.lbl_image.setPixmap(scaled)


if __name__ == "__main__":

    model_path = 'mp/blaze_face_short_range.tflite'

    BaseOptions = mp.tasks.BaseOptions
    FaceDetector = mp.tasks.vision.FaceDetector
    FaceDetectorOptions = mp.tasks.vision.FaceDetectorOptions
    VisionRunningMode = mp.tasks.vision.RunningMode

    # Create a face detector instance with the video mode:
    options = FaceDetectorOptions(
        base_options=BaseOptions(model_asset_path=model_path),
        running_mode=VisionRunningMode.IMAGE)

    detector = FaceDetector.create_from_options(options)

    app = QtWidgets.QApplication(sys.argv)
    window = MainWindow()
    window.show()
    sys.exit(app.exec())
