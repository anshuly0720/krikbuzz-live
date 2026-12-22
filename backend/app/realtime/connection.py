"""One fan's WebSocket: first the balls they missed, then everything live."""

import asyncio
import logging
from collections.abc import Awaitable, Callable

from fastapi import WebSocket, WebSocketDisconnect

from app.realtime.hub import Cursor, Frame, Room

log = logging.getLogger("uvicorn.error")

# Messages waiting for one slow fan. When it is full we disconnect them, so one bad
# connection can never use up our memory. They reconnect and get what they missed.
QUEUE_SIZE = 256

TOO_SLOW = 4408
TRY_AGAIN = 1011

# Returns the first messages for this fan, and the seq of the last ball they then have
Opening = Callable[[], Awaitable[tuple[list[str], int]]]


class Connection:
    def __init__(self, websocket: WebSocket) -> None:
        self.websocket = websocket
        self.queue: asyncio.Queue[Frame] = asyncio.Queue(QUEUE_SIZE)
        self.too_slow = asyncio.Event()

    def offer(self, frame: Frame) -> None:
        """Called by the hub. Never waits, so a slow fan can't hold up the others."""
        try:
            self.queue.put_nowait(frame)
        except asyncio.QueueFull:
            self.too_slow.set()

    async def serve(self, room: Room, opening: Opening) -> None:
        """Runs until the fan leaves."""
        room.listeners.add(self)  # from here on, live messages wait in our queue
        tasks = [
            asyncio.create_task(self._send(opening)),
            asyncio.create_task(self._until_closed()),
            asyncio.create_task(self.too_slow.wait()),
        ]
        sending = tasks[0]
        try:
            await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        finally:
            room.listeners.discard(self)
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)

        if self.too_slow.is_set():
            await self._close(TOO_SLOW, "too slow, please reconnect")
        elif not sending.cancelled() and (error := sending.exception()):
            if not isinstance(error, WebSocketDisconnect):
                log.warning("closing a WebSocket after an error: %r", error)
                await self._close(TRY_AGAIN, "please reconnect")

    async def _send(self, opening: Opening) -> None:
        messages, last_seq = await opening()
        for text in messages:
            await self.websocket.send_text(text)
        cursor = Cursor(last_seq)
        while True:
            seq, text = await self.queue.get()
            if cursor.accept(seq):  # skips balls that were also in the opening
                await self.websocket.send_text(text)

    async def _until_closed(self) -> None:
        """Fans have nothing to say here, but reading is how we notice that they left."""
        while (await self.websocket.receive())["type"] != "websocket.disconnect":
            pass

    async def _close(self, code: int, reason: str) -> None:
        try:
            # A stuck connection can't even take the goodbye, so don't wait for long
            await asyncio.wait_for(self.websocket.close(code, reason), 5)
        except Exception:
            pass  # already gone
