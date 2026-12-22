import asyncio
import json
from aiohttp import WSMsgType, web
from aiortc import RTCPeerConnection, RTCSessionDescription
from aiortc.contrib.media import MediaRelay

pcs = set()
viewer_sockets = set()
sender_socket = None
relay = MediaRelay()
active_tracks = {"video": None, "audio": None}


async def broadcast_json(pyload):
    """Enviamos un mensaje json al emisor y a los receptores que se conectan"""
    targets = list(viewer_sockets)
    if sender_socket and not sender_socket.closed:
        targets.append(sender_socket)

    for ws in targets:
        if not ws.closed:
            try:
                await ws.send_json(pyload)
            except Exception:
                pass

async def broadcast_viewer_count():
    await broadcast_json({"type": "stats", "viewers": len(viewer_sockets)})


async def notify_viewers():
    """Avisa a todos los receptores conectados que deben renegociar su conexión."""
    for ws in list(viewer_sockets):
        if not ws.closed:
            try:
                await ws.send_json({"type": "renegotiate"})
            except Exception:
                pass


async def websocket_handler(request):
    global sender_socket
    ws = web.WebSocketResponse()
    await ws.prepare(request)

    pc = RTCPeerConnection()
    pcs.add(pc)
    role = "viewer"

    @pc.on("connectionstatechange")
    async def on_connectionstatechange():
        global sender_socket
        print(f"[{role}] Estado de conexión: {pc.connectionState}")
        if pc.connectionState in ("failed", "closed", "disconnected"):
            if role == "sender" and sender_socket is ws:
                active_tracks["video"] = None
                active_tracks["audio"] = None
                sender_socket = None
                await broadcast_json(
                    {
                        "type": "system", "text": "El emisor ha finalizado la transmisión."
                    }
                )
            await pc.close()
            pcs.discard(pc)

    try:
        async for msg in ws:
            if msg.type != WSMsgType.TEXT:
                continue

            data = json.loads(msg.data)
            msg_type = data.get("type")

            if data["type"] == "offer":
                role = data.get("role", "viewer")
                offer_sdp = RTCSessionDescription(
                    sdp=data["sdp"], type=data["type"]
                )

                if role == "sender":
                    """Permitimos solo un streming a la vez"""
                    if sender_socket is not None and not sender_socket.closed and sender_socket is not ws:
                        await ws.send_json(
                            {
                                "type": "error", "message": "Ya hay un emisor en este momento",
                            }
                        )
                        await ws.close()
                        break
                    sender_socket = ws
                    print("Emisor conectado.")
                    await broadcast_json(
                        {
                            "type": "system", "text": "El emisor inicio transmision"
                        }
                    )

                    @pc.on("track")
                    def on_track(track):
                        print("Audio correcto: {track.kind}")
                        if track.kind == "video":
                            active_tracks["video"] = track
                        elif track.kind == "audio":
                            active_tracks["audio"] = track

                        asyncio.create_task(notify_viewers())

                        @track.on("ended")
                        def on_ended():
                            active_tracks[track.kind] = None

                elif role == "viewer":
                    viewer_sockets.add(ws)
                    await broadcast_viewer_count()

                    existing_kind = {
                        sender.track.kind 
                        for sender in pc.getSenders()
                        if sender.track
                    }

                    if active_tracks["video"] and "video" not in existing_kind:
                        pc.addTrack(
                            relay.subscribe(active_tracks["video"], buffered=False)
                        )
                    if active_tracks["audio"] and "audio" not in existing_kind:
                        pc.addTrack(
                            relay.subscribe(active_tracks["audio"], buffered=False)
                        )

                await pc.setRemoteDescription(offer_sdp)
                answer = await pc.createAnswer()
                await pc.setLocalDescription(answer)

                await ws.send_json(
                    {
                        "type": pc.localDescription.type,
                        "sdp": pc.localDescription.sdp,
                    }
                )
                await broadcast_viewer_count()

            elif msg_type == "chat":
                user = data.get("user", "Anonimo").strip() or "Anonimo"
                text = data.get("text", "").strip()
                if text:
                    await broadcast_json(
                        {
                            "type": "chat",
                            "user": user,
                            "text": text,
                            "role": role,
                        }
                    )
            
    finally:
        if ws in viewer_sockets:
            viewer_sockets.discard(ws)
            await broadcast_viewer_count()

        if role == "sender" and sender_socket is ws:
            active_tracks["audio"] = None
            active_tracks["video"] = None
            sender_socket = None 
            await broadcast_json(
                {
                    "type": "system", "text": "El emisor se fue"
                }
            )
        await pc.close()
        pcs.discard(pc)

    return ws


async def on_shutdown(app):
    await asyncio.gather(*[pc.close() for pc in pcs])
    pcs.clear()


app = web.Application()
app.router.add_get("/ws", websocket_handler)
app.on_shutdown.append(on_shutdown)

if __name__ == "__main__":
    host = "0.0.0.0"
    port = 3010
    print(f"Servidor WebRTC listo en://{host}:{port}/ws")
    web.run_app(app, host=host, port=port)
