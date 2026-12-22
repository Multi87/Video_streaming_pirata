from PySide6 import QtWidgets
from PySide6.QtCore import QThread, Signal, Qt
from PySide6.QtWidgets import QMainWindow, QMessageBox
from mediapipe.tasks import python as mp_python
from mediapipe.tasks.python import vision as mp_vision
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
import os
import math


HOST = "3.146.156.163"
PORT = "3010"
SERVER_WS_URL = f"ws://{HOST}:{PORT}/ws"

FACE_MODEL_PATH = "mp/blaze_face_short_range.tflite"
HAND_MODEL_PATH = "mp/hand_landmarker.task"
DEBUG = True


def load_png_optional(path:str):
    if os.path.exists(path):
        img = cv2.imread(path, cv2.IMREAD_UNCHANGED)
        if img is not None and img.shape[2] == 4:
            return img 
        return None

class WebRTCThread(QThread):
    frame_received = Signal(QImage)
    chat_received = Signal(str,str,str)
    system_message = Signal(str)
    viewer_count_changed = Signal(int)
    error_occurred = Signal(str)
    
    def __init__(self, camera_index: int = 0):
        super().__init__()
        self.camera_index = camera_index
        self._loop = None
        self._stop_event = None
        self._ws = None
        self.video_track = None
        self.audio_track = None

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

    def set_effect(self, name: str, enabled: bool):
        if self.video_track is not None:
            self.video_track.effects[name] = enabled
    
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
                "role": "sender",
            }
        )

    def _emit_preview(self, frame):
        rgb_image = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        h, w, ch = rgb_image.shape
        qimg = QImage(
            rgb_image.data, w, h, ch * w, QImage.Format.Format_RGB888
        ).copy()
        self.frame_received.emit(qimg)

    async def _main_loop(self):
        pc = RTCPeerConnection()
        local_tracks = []

        self.video_track = OpenCVVideoTrack(self.camera_index, self._emit_preview)
        self.audio_track = MicrophoneAudioTrack()
        local_tracks.extend([self.video_track, self.audio_track])
        pc.addTrack(self.video_track)
        pc.addTrack(self.audio_track)

        try:
            async with ClientSession() as session:
                async with session.ws_connect(SERVER_WS_URL) as ws:
                    self._ws = ws
                    await self._send_offer(pc, ws)
                    print(f"Conectado como 'emisor'. Esperando señalización...")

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
                            elif msg_type == "error":
                                self.error_occurred.emit(
                                    data.get("message", "Error del servidor.")
                                )
                                self._stop_event.set()
                    ws_task = asyncio.create_task(listen_ws())
                    stop_task = asyncio.create_task(self._stop_event.wait())
                    await asyncio.wait(
                        [ws_task, stop_task], return_when=asyncio.FIRST_COMPLETED
                    )
                    ws_task.cancel()
                    stop_task.cancel()
        finally:
            self._ws = None
            for t in local_tracks:
                t.stop()
            await pc.close()


class OpenCVVideoTrack(VideoStreamTrack):
    kind = "video"

    def __init__(self, camera_index=0, preview_callback=None):
        super().__init__()
        self.cap = cv2.VideoCapture(camera_index)
        self.preview_callback = preview_callback

        self.effects = {
            "glasses": False,
            "mustache": False,
            "beer": False,
            "peace": False,
            "like": False,
            "wave": False,
            "rock": False,
            "idea": False,
        }

        self.img_glasses = load_png_optional("imgs/lentes.png")
        self.img_mustache = load_png_optional("imgs/mustache.png")
        self.img_beer = load_png_optional("imgs/cerveza.png")
        self.img_peace = load_png_optional("imgs/paz.png")
        self.img_like = load_png_optional("imgs/like.png")
        self.img_idea = load_png_optional("imgs/idea.png")

        face_opts = mp_vision.FaceDetectorOptions(
            base_options=mp_python.BaseOptions(model_asset_path=FACE_MODEL_PATH),
            running_mode=mp_vision.RunningMode.IMAGE,
        )
        self.face_detector = mp_vision.FaceDetector.create_from_options(face_opts)

        hand_opts = mp_vision.HandLandmarkerOptions(
            base_options=mp_python.BaseOptions(model_asset_path=HAND_MODEL_PATH),
            num_hands=2,
            min_hand_detection_confidence=0.5,
            running_mode=mp_vision.RunningMode.IMAGE,
        )
        self.hand_landmarker = mp_vision.HandLandmarker.create_from_options(hand_opts)


    def _any_hand_effect_enabled(self) -> bool:
        return any(
            self.effects[k] for k in ("beer", "peace", "like", "wave", "rock", "idea")
        )

    def _fingers_state(self, hand_landmarks):
        lm = hand_landmarks

        def dist(a, b):
            return math.hypot(lm[a].x - lm[b].x, lm[a].y - lm[b].y)
        
        thumb_up = dist(4, 17) > dist(3, 17) * 1.15
        index_up = lm[8].y < lm[6].y
        middle_up = lm[12].y < lm[10].y
        ring_up = lm[16].y < lm[14].y
        pinky_up = lm[20].y < lm[18].y

        return (thumb_up, index_up, middle_up, ring_up, pinky_up)

    def _detect_gesture(self, hand_landmarks) -> str | None:
        thumb, index, middle, ring, pinky = self._fingers_state(hand_landmarks)

        if thumb and not index and not middle and not ring and pinky:
            return "beer"
  
        if not thumb and index and middle and not ring and not pinky:
            return "peace"
      
        if thumb and not index and not middle and not ring and not pinky:
            return "like"
      
        if thumb and index and middle and ring and pinky:
            return "wave"

        if not thumb and index and not middle and not ring and pinky:
            return "rock"
        
        if not thumb and index and not middle and not ring and not pinky:
            return "idea"
        return None

    def _apply_hand_effect(self, frame, gesture: str, hand_landmarks):
        h, w = frame.shape[:2]

        cx = int(hand_landmarks[9].x * w)
        cy = int(hand_landmarks[9].y * h)

        wrist_x = int(hand_landmarks[0].x * w)
        wrist_y = int(hand_landmarks[0].y * h)
        hand_size = max(80, int(math.hypot(cx - wrist_x, cy - wrist_y) * 2.2))

        if gesture == "beer" and self.effects["beer"]:
            if self.img_beer is not None:
                beer = cv2.resize(self.img_beer, (hand_size, int(hand_size * 1.25)))
                self.add_transparent_image(
                    frame, beer, cx - beer.shape[1] // 2, cy - beer.shape[0] // 2
                )
            else:

                bw, bh = int(hand_size * 0.6), int(hand_size * 0.85)
                x1, y1 = cx - bw // 2, cy - bh // 2
                cv2.rectangle(frame, (x1, y1 + 15), (x1 + bw, y1 + bh), (0, 180, 255), -1)
                cv2.rectangle(frame, (x1, y1), (x1 + bw, y1 + 20), (245, 245, 245), -1)
                cv2.rectangle(frame, (x1 + bw, y1 + 25), (x1 + bw + 16, y1 + bh - 15), (220, 220, 220), 4)
                cv2.putText(frame, "SALUD!", (x1 - 5, y1 - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 215, 255), 2)

        elif gesture == "peace" and self.effects["peace"]:
            if self.img_peace is not None:
                icon = cv2.resize(self.img_peace, (hand_size, hand_size))
                self.add_transparent_image(frame, icon, cx - hand_size // 2, cy - hand_size)
            else:
                cv2.circle(frame, (cx, cy - hand_size // 2), 35, (255, 105, 180), 4)
                cv2.putText(frame, "PAZ!", (cx - 35, cy - hand_size // 2 - 45),
                            cv2.FONT_HERSHEY_DUPLEX, 0.9, (255, 180, 255), 2)

        elif gesture == "like" and self.effects["like"]:
            if self.img_like is not None:
                icon = cv2.resize(self.img_like, (hand_size, hand_size))
                self.add_transparent_image(frame, icon, cx - hand_size // 2, cy - hand_size)
            else:
                cv2.rectangle(frame, (cx - 55, cy - 90), (cx + 55, cy - 45), (255, 120, 0), -1)
                cv2.putText(frame, "LIKE +1", (cx - 48, cy - 60),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.75, (255, 255, 255), 2)

        elif gesture == "wave" and self.effects["wave"]:
            cv2.rectangle(frame, (15, 15), (w - 15, h - 15), (0, 255, 200), 6)
            cv2.putText(frame, "HOLA STREAM!", (40, 65),
                        cv2.FONT_HERSHEY_DUPLEX, 1.2, (0, 255, 200), 3)

        elif gesture == "rock" and self.effects["rock"]:
            # Tinte rojo/neón de energía sobre el frame
            overlay = np.full_like(frame, (30, 0, 180))
            cv2.addWeighted(frame, 0.8, overlay, 0.2, 0, frame)
            cv2.putText(frame, "ROCK ON!", (cx - 70, max(50, cy - hand_size // 2)),
                        cv2.FONT_HERSHEY_DUPLEX, 1.1, (0, 140, 255), 3)

        elif gesture == "idea" and self.effects["idea"]:
            tip_x = int(hand_landmarks[8].x * w)
            tip_y = int(hand_landmarks[8].y * h)
            if self.img_idea is not None:
                size = int(hand_size * 0.7)
                icon = cv2.resize(self.img_idea, (size, size))
                self.add_transparent_image(frame, icon, tip_x - size // 2, tip_y - size - 10)
            else:
                cv2.circle(frame, (tip_x, max(30, tip_y - 35)), 24, (0, 255, 255), -1)
                cv2.putText(frame, "IDEA!", (tip_x - 32, max(20, tip_y - 68)),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 255), 2)
    def _process_frame(self, frame):
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)

        # 1. Efectos faciales (Lentes y Bigote)
        if self.effects["glasses"] or self.effects["mustache"]:
            face_result = self.face_detector.detect(mp_image)
            for detection in face_result.detections:
                bbox = detection.bounding_box
                x, y, bw, bh = bbox.origin_x, bbox.origin_y, bbox.width, bbox.height

                if DEBUG:
                    cv2.rectangle(frame, (x, y), (x + bw, y + bh), (0, 255, 0), 2)

                if self.effects["glasses"] and self.img_glasses is not None:
                    tmp = cv2.resize(self.img_glasses, (bw, max(1, int(bh * 0.25))))
                    self.add_transparent_image(frame, tmp, x, y + int(bh * 0.15))

                if self.effects["mustache"] and self.img_mustache is not None:
                    tmp = cv2.resize(
                        self.img_mustache, (max(1, int(bw * 0.8)), max(1, int(bh * 0.2)))
                    )
                    self.add_transparent_image(
                        frame, tmp, x + int(bw * 0.1), y + int(bh * 0.55)
                    )

        # 2. Detección de los 6 gestos con manos
        if self._any_hand_effect_enabled():
            hand_result = self.hand_landmarker.detect(mp_image)
            if hand_result.hand_landmarks:
                for hand_lm in hand_result.hand_landmarks:
                    gesture = self._detect_gesture(hand_lm)
                    if gesture:
                        self._apply_hand_effect(frame, gesture, hand_lm)

        return frame
    
    async def recv(self):
        pts, time_base = await self.next_timestamp()
        ret, frame = await asyncio.to_thread(self.cap.read)
        if not ret:
            raise Exception("Error al leer frame de la cámara")

        frame = await asyncio.to_thread(self._process_frame, frame)

        if self.preview_callback:
            self.preview_callback(frame)

        video_frame = VideoFrame.from_ndarray(frame, format="bgr24")
        video_frame.pts = pts
        video_frame.time_base = time_base
        return video_frame

    def stop(self):
        super().stop()
        if self.cap.isOpened():
            self.cap.release()
        self.face_detector.close()
        self.hand_landmarker.close()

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

        fg_crop = foreground[fg_y : fg_y + h, fg_x : fg_x + w]
        bg_crop = background[bg_y : bg_y + h, bg_x : bg_x + w]

        alpha = fg_crop[:, :, 3:4] / 255.0
        composite = bg_crop * (1.0 - alpha) + fg_crop[:, :, :3] * alpha
        background[bg_y : bg_y + h, bg_x : bg_x + w] = composite.astype(np.uint8)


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
        self.setWindowTitle(self.windowTitle() + " [Emisor]")
        self.inputUser.setText("Emisor")

        self.worker = WebRTCThread(0)
        self.worker.frame_received.connect(self.updateImage)
        self.worker.chat_received.connect(self.appendChat)
        self.worker.system_message.connect(self.appendSystem)
        self.worker.viewer_count_changed.connect(
            lambda n: self.lblViewers.setText(f"Espectadores conectados: {n}")
        )

        self.btnGlasses.toggled.connect(lambda v: self.worker.set_effect("glasses", v))
        self.btnMustach.toggled.connect(lambda v: self.worker.set_effect("mustache", v))
        self.btnBeer.toggled.connect(lambda v: self.worker.set_effect("beer", v))
        self.btnPeace.toggled.connect(lambda v: self.worker.set_effect("peace", v))
        self.btnLike.toggled.connect(lambda v: self.worker.set_effect("like", v))
        self.btnWave.toggled.connect(lambda v: self.worker.set_effect("wave", v))
        self.btnRock.toggled.connect(lambda v: self.worker.set_effect("rock", v))
        self.btnIdea.toggled.connect(lambda v: self.worker.set_effect("idea", v))

        # inicia el worker
        self.btnSend.clicked.connect(self.sendChat)
        self.inputMsg.returnPressed.connect(self.sendChat)

        self.worker.start()

    def sendChat(self):
            text = self.inputMsg.text().strip()
            user = self.inputUser.text().strip() or "Emisor"
            if text:
                self.worker.send_chat(user, text)
                self.inputMsg.clear()

    def appendChat(self, user: str, text: str, role: str):
        color = "#d32f2f" if role == "sender" else "#1565c0"
        self.txtChat.append(f'<b style="color:{color};">{user}:</b> {text}')

    def appendSystem(self, text: str):
        self.txtChat.append(f'<i style="color:#666;">[Sistema] {text}</i>')

    def showError(self, msg: str):
        QMessageBox.warning(self, "Error de Transmisión", msg)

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
