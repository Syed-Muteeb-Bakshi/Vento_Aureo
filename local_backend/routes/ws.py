"""
ws.py  -  the WebSocket endpoint browsers connect to.
"""

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from local_backend.services.ws_manager import manager

router = APIRouter(tags=["websocket"])


@router.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await manager.connect(websocket)
    try:
        while True:
            # We never expect messages from the browser. This loop just keeps
            # the connection open and raises WebSocketDisconnect when it closes.
            await websocket.receive_text()
    except WebSocketDisconnect:
        manager.disconnect(websocket)
        