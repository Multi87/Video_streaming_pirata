import asyncio
import json
from aiohttp import WSMsgType, web
from aiortc import RTCPeerConnection, RTCSessionDescription
from aiortc.contrib.media import MediaRelay

pcs = set()
viewer_sockets = set()
relay = MediaRelay()
active_tracks = {"video": None, "audio": None}


async def notify_viewers():
    """Avisa a todos los receptores conectados que deben renegociar su conexión."""
    for ws in list(viewer_sockets):
        if not ws.closed:
            await ws.send_json({"type": "renegotiate"})


async def websocket_handler(request):
    ws = web.WebSocketResponse()
    await ws.prepare(request)

    pc = RTCPeerConnection()
    pcs.add(pc)
    role = "viewer"

    @pc.on("connectionstatechange")
    async def on_connectionstatechange():
        print(f"[{role}] Estado de conexión: {pc.connectionState}")
        if pc.connectionState in ("failed", "closed", "disconnected"):
            if role == "sender":
                active_tracks["video"] = None
                active_tracks["audio"] = None
            await pc.close()
            pcs.discard(pc)

    try:
        async for msg in ws:
            if msg.type == WSMsgType.TEXT:
                data = json.loads(msg.data)

                if data["type"] == "offer":
                    role = data.get("role", "viewer")
                    offer_sdp = RTCSessionDescription(
                        sdp=data["sdp"], type=data["type"]
                    )

                    if role == "sender":
                        print("Emisor conectado.")

                        @pc.on("track")
                        def on_track(track):
                            print(f"Pista recibida del emisor: {track.kind}")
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
                        existing_kinds = {
                            sender.track.kind
                            for sender in pc.getSenders()
                            if sender.track
                        }

                        if (
                            active_tracks["video"]
                            and "video" not in existing_kinds
                        ):
                            pc.addTrack(relay.subscribe(
                                active_tracks["video"], buffered=False))
                        if (
                            active_tracks["audio"]
                            and "audio" not in existing_kinds
                        ):
                            pc.addTrack(relay.subscribe(
                                active_tracks["audio"], buffered=False))

                    await pc.setRemoteDescription(offer_sdp)
                    answer = await pc.createAnswer()
                    await pc.setLocalDescription(answer)

                    await ws.send_json(
                        {
                            "type": pc.localDescription.type,
                            "sdp": pc.localDescription.sdp,
                        }
                    )

    finally:
        viewer_sockets.discard(ws)
        if role == "sender":
            active_tracks["video"] = None
            active_tracks["audio"] = None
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
    port = 8080
    print(f"Servidor WebRTC listo en://{host}:{port}/ws")
    web.run_app(app, host=host, port=port)
