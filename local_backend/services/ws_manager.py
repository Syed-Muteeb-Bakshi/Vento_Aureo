"""
ws_manager.py  -  remembers which browsers are connected and pushes a
message to all of them.
"""

from typing import List

from fastapi import WebSocket


class ConnectionManager:
    def __init__(self) -> None:
        self._connections: List[WebSocket] = []

    async def connect(self, websocket: WebSocket) -> None:
        await websocket.accept()  # finish the WebSocket handshake
        self._connections.append(websocket)

    def disconnect(self, websocket: WebSocket) -> None:
        if websocket in self._connections:
            self._connections.remove(websocket)

    async def broadcast(self, message: dict) -> None:
        # Loop over a copy: we may remove dead connections while looping.
        for websocket in list(self._connections):
            try:
                await websocket.send_json(message)
            except Exception:
                self.disconnect(websocket)  # browser closed; forget it


# One shared instance for the whole app. Both the POST route and the /ws
# route import this same object, so they see the same list of browsers.
manager = ConnectionManager()