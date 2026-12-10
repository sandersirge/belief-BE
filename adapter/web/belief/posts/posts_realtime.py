"""In-process WebSocket fan-out for viewer-authorized post events.

AI assistance: developed by the team: Sander Sirge's changes made with Claude
(Anthropic) and those by Ralf Andreas Vendel with GitHub Copilot (auto mode,
GPT-6) assisting, then reviewed and tested by the team. Starting without a
database (no exception when the listener cannot connect yet) by Sander Sirge
with Claude Code (Claude Opus 5.5, Dec 2026). See README.md#ai-usage.
"""

import asyncio
import logging
from dataclasses import dataclass, field
from functools import partial
from threading import Event, RLock, Thread

from fastapi import WebSocket
from starlette.websockets import WebSocketDisconnect

from adapter.db.beliefdb.auth.repository.auth_repository import AuthRepository
from adapter.db.beliefdb.posts.post_event_bus import (
    listen_for_post_events,
    publish_post_event,
)
from adapter.db.beliefdb.posts.repository.posts_repository import PostsRepository
from adapter.observability.belief_metrics import get_metrics
from adapter.web.belief.posts.post_response import PostResponse

logger = logging.getLogger(__name__)

# How long `start` waits for the first LISTEN before it lets the app start anyway.
LISTENER_CONNECT_WAIT_S = 5.0


@dataclass(slots=True)
class _PostEvent:
    event_type: str
    post_id: int | None
    repository: PostsRepository


@dataclass(slots=True)
class _Connection:
    loop: asyncio.AbstractEventLoop
    user_id: int | None
    session_hash: str | None
    auth_repository: AuthRepository
    queue: asyncio.Queue[_PostEvent] = field(default_factory=asyncio.Queue)
    task: asyncio.Task[None] | None = None


class PostEvents:
    """Keeps active sockets and sends each viewer only visible post data."""

    def __init__(self) -> None:
        self._connections: dict[WebSocket, _Connection] = {}
        self._tasks: set[asyncio.Task[None]] = set()
        self._lock = RLock()
        self._listener_stop = Event()
        self._listener_ready = Event()
        self._listener_thread: Thread | None = None

    def start(self, repository: PostsRepository) -> None:
        """Start this replica's PostgreSQL listener before serving requests.

        Waits up to `LISTENER_CONNECT_WAIT_S` for the first `LISTEN`. Without a
        database it only logs a warning: the listener thread keeps reconnecting
        every second, and the pod stays NotReady until the database answers
        (`/readyz`), so it misses no events that clients could see.
        """
        with self._lock:
            if self._listener_thread is not None and self._listener_thread.is_alive():
                return
            self._listener_stop.clear()
            self._listener_ready.clear()
            self._listener_thread = Thread(
                target=listen_for_post_events,
                args=(
                    partial(self.receive, repository=repository),
                    self._listener_stop,
                    self._listener_ready,
                    partial(self.reload_clients, repository=repository),
                ),
                name="post-event-listener",
                daemon=True,
            )
            self._listener_thread.start()
        if not self._listener_ready.wait(timeout=LISTENER_CONNECT_WAIT_S):
            logger.warning(
                "Post event listener has not connected to PostgreSQL yet; "
                "it keeps trying in the background"
            )

    def has_listened(self) -> bool:
        """Return whether the listener has connected at least once.

        After that, a lost connection is covered by the listener itself: on
        reconnecting it tells every client to reload, so no event is lost for
        good. Before it, the pod must not be ready (`/readyz`).

        Returns:
            bool: True once the first `LISTEN` succeeded.
        """
        return self._listener_ready.is_set()

    def stop(self) -> None:
        """Stop the listener and wait briefly for its connection to close."""
        with self._lock:
            thread = self._listener_thread
            self._listener_stop.set()
        if thread is not None:
            thread.join(timeout=4)
        with self._lock:
            if self._listener_thread is thread and (
                thread is None or not thread.is_alive()
            ):
                self._listener_thread = None

    async def shutdown(self) -> None:
        """Stop event intake and clean up workers during process shutdown."""
        self.stop()
        with self._lock:
            connections = tuple(self._connections.items())

        for websocket, connection in connections:
            try:
                await websocket.close(code=1001, reason="Server shutting down")
            except (OSError, RuntimeError, WebSocketDisconnect) as error:
                self._log_transport_error("closing during server shutdown", error)
            finally:
                self._remove_connection(websocket, connection)

        tasks = tuple(self._tasks)
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)

    async def connect(
        self,
        websocket: WebSocket,
        user_id: int | None,
        session_hash: str | None,
        auth_repository: AuthRepository,
    ) -> None:
        """Accept and register a WebSocket connection."""
        await websocket.accept()
        connection = _Connection(
            loop=asyncio.get_running_loop(),
            user_id=user_id,
            session_hash=session_hash,
            auth_repository=auth_repository,
        )
        task = connection.loop.create_task(self._run_connection(websocket, connection))
        connection.task = task
        with self._lock:
            self._connections[websocket] = connection
            self._tasks.add(task)
        get_metrics().websocket_opened()
        task.add_done_callback(partial(self._task_done, websocket, connection))

    def disconnect(self, websocket: WebSocket) -> None:
        """Remove a disconnected client."""
        self._remove_connection(websocket)

    def _remove_connection(
        self,
        websocket: WebSocket,
        expected: _Connection | None = None,
        *,
        cancel_task: bool = True,
    ) -> None:
        with self._lock:
            connection = self._connections.get(websocket)
            if connection is None or (
                expected is not None and connection is not expected
            ):
                return
            del self._connections[websocket]
        get_metrics().websocket_closed()

        task = connection.task
        if cancel_task and task is not None and not task.done():
            try:
                connection.loop.call_soon_threadsafe(self._cancel_task, task)
            except RuntimeError:
                logger.warning(
                    "Unable to cancel a disconnected WebSocket worker",
                    exc_info=True,
                )

    @staticmethod
    def _cancel_task(task: asyncio.Task[None]) -> None:
        task.cancel()

    def publish(self, event_type: str, post_id: int) -> None:
        """Publish a compact event for every backend replica to receive."""
        publish_post_event(event_type, post_id)

    def receive(
        self, event_type: str, post_id: int, repository: PostsRepository
    ) -> None:
        """Schedule a viewer-shaped update for this replica's connected clients."""
        self._schedule_event(_PostEvent(event_type, post_id, repository))

    def reload_clients(self, repository: PostsRepository) -> None:
        """Reconnect local clients so they reload the authorized post snapshot."""
        self._schedule_event(_PostEvent("posts.reload", None, repository))

    def _schedule_event(self, event: _PostEvent) -> None:
        with self._lock:
            connections = tuple(self._connections.items())
        for websocket, connection in connections:
            try:
                connection.loop.call_soon_threadsafe(
                    self._enqueue, websocket, connection, event
                )
            except RuntimeError:
                logger.warning(
                    "Unable to schedule a post update for a WebSocket",
                    exc_info=True,
                )
                self._remove_connection(websocket, connection, cancel_task=False)

    def _enqueue(
        self, websocket: WebSocket, connection: _Connection, event: _PostEvent
    ) -> None:
        with self._lock:
            if self._connections.get(websocket) is not connection:
                return
            connection.queue.put_nowait(event)

    async def _run_connection(
        self, websocket: WebSocket, connection: _Connection
    ) -> None:
        while True:
            event = await connection.queue.get()
            try:
                keep_running = await self._send(websocket, connection, event)
            finally:
                connection.queue.task_done()
            if not keep_running:
                return

    def _task_done(
        self,
        websocket: WebSocket,
        connection: _Connection,
        task: asyncio.Task[None],
    ) -> None:
        with self._lock:
            self._tasks.discard(task)
        if task.cancelled():
            self._remove_connection(websocket, connection, cancel_task=False)
            return
        if (error := task.exception()) is not None:
            logger.error(
                "Unable to deliver post update over WebSocket",
                exc_info=(type(error), error, error.__traceback__),
            )
        self._remove_connection(websocket, connection, cancel_task=False)

    async def _send(
        self,
        websocket: WebSocket,
        connection: _Connection,
        event: _PostEvent,
    ) -> bool:
        session_hash = connection.session_hash
        if session_hash:
            session_user = await asyncio.to_thread(
                connection.auth_repository.get_user_for_session,
                session_hash,
            )
            if session_user is None:
                return await self._close_invalid_session(websocket, connection)

        if event.event_type == "posts.reload":
            return await self._request_feed_reload(websocket, connection)

        if event.post_id is None:
            logger.error("Received a post event without a post id")
            return True

        entity = await asyncio.to_thread(
            event.repository.get_for_viewer, event.post_id, connection.user_id
        )
        if entity is None:
            return await self._send_json(
                websocket,
                connection,
                {"type": "post.removed", "post_id": event.post_id},
            )
        response = PostResponse.from_entity(entity, connection.user_id)
        if event.event_type == "post.created" and entity.is_private:
            return True
        return await self._send_json(
            websocket,
            connection,
            {"type": event.event_type, "post": response.model_dump(mode="json")},
        )

    async def _request_feed_reload(
        self, websocket: WebSocket, connection: _Connection
    ) -> bool:
        try:
            await websocket.close(code=1012, reason="Post feed resync")
        except (OSError, RuntimeError, WebSocketDisconnect) as error:
            self._log_transport_error("requesting a feed refresh", error)
        finally:
            self._remove_connection(websocket, connection, cancel_task=False)
        return False

    async def _close_invalid_session(
        self, websocket: WebSocket, connection: _Connection
    ) -> bool:
        try:
            await websocket.close(code=1008)
        except (OSError, RuntimeError, WebSocketDisconnect) as error:
            self._log_transport_error("closing an invalid session", error)
        finally:
            self._remove_connection(websocket, connection, cancel_task=False)
        return False

    async def _send_json(
        self,
        websocket: WebSocket,
        connection: _Connection,
        message: dict[str, object],
    ) -> bool:
        try:
            await websocket.send_json(message)
        except (OSError, RuntimeError, WebSocketDisconnect) as error:
            self._log_transport_error("sending a post update", error)
            self._remove_connection(websocket, connection, cancel_task=False)
            return False
        return True

    @staticmethod
    def _log_transport_error(operation: str, error: Exception) -> None:
        logger.warning(
            "WebSocket transport disconnected while %s",
            operation,
            exc_info=(type(error), error, error.__traceback__),
        )


post_events = PostEvents()


async def wait_for_disconnect(websocket: WebSocket) -> None:
    """Keep a socket open until its peer disconnects."""
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        post_events.disconnect(websocket)
