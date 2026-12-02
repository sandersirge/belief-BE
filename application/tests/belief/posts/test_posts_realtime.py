"""Focused concurrency tests for the authenticated post WebSocket feed.

AI assistance: developed by the team: Sander Sirge's changes made with Claude
(Anthropic) and those by Ralf Andreas Vendel with GitHub Copilot (auto mode,
GPT-6) assisting, then reviewed and tested by the team. See README.md#ai-usage.
"""

import asyncio
import json
import threading
from threading import Event, Thread
from types import SimpleNamespace
from unittest.mock import MagicMock, create_autospec

import pytest
from starlette.types import Message, Scope
from starlette.websockets import WebSocket, WebSocketDisconnect

from adapter.db.beliefdb.auth.entity.account_entity import AccountEntity
from adapter.db.beliefdb.auth.repository.auth_repository import AuthRepository
from adapter.db.beliefdb.posts import post_event_bus
from adapter.db.beliefdb.posts.entity.post_entity import PostEntity
from adapter.db.beliefdb.posts.repository.posts_repository import PostsRepository
from adapter.web.belief.posts import posts_websocket_controller
from adapter.web.belief.posts.posts_realtime import PostEvents
from application.composition import get_resolve_session_usecase


class _Socket(WebSocket):
    def __init__(
        self,
        headers: list[tuple[bytes, bytes]] | None = None,
        fail_on_send: bool = False,
    ) -> None:
        self.messages: asyncio.Queue[dict[str, object]] = asyncio.Queue()
        self.closed = asyncio.Event()
        self.send_attempted = asyncio.Event()
        self.close_code: int | None = None
        self.receive_count = 0

        async def receive() -> Message:
            self.receive_count += 1
            if self.receive_count == 1:
                return {"type": "websocket.connect"}
            return {"type": "websocket.disconnect", "code": 1000}

        async def send(message: Message) -> None:
            if message["type"] == "websocket.send":
                self.send_attempted.set()
                if fail_on_send:
                    raise WebSocketDisconnect()
                data = message.get("text")
                if data is None:
                    binary_data = message.get("bytes")
                    data = (
                        binary_data.decode("utf-8")
                        if isinstance(binary_data, bytes)
                        else "{}"
                    )
                if not isinstance(data, str):
                    data = "{}"
                self.messages.put_nowait(json.loads(data))
            elif message["type"] == "websocket.close":
                self.close_code = message["code"]
                self.closed.set()

        scope: Scope = {
            "type": "websocket",
            "asgi": {"version": "3.0", "spec_version": "2.4"},
            "scheme": "ws",
            "server": ("testserver", 80),
            "client": ("testclient", 123),
            "root_path": "",
            "path": "/ws/posts",
            "raw_path": b"/ws/posts",
            "query_string": b"",
            "headers": headers or [],
            "subprotocols": [],
        }
        super().__init__(scope, receive, send)


def _auth_repository() -> MagicMock:
    """An auth repository whose sessions resolve to viewer 2 until revoked."""
    repository = create_autospec(AuthRepository, instance=True)
    repository.get_user_for_session.return_value = AccountEntity(2, "viewer")
    return repository


class _PostSnapshots:
    """`get_for_viewer` side effect whose first read can be held open.

    Lets a test interleave a privacy change with an in-flight snapshot read
    to check that per-connection event ordering survives slow reads.
    """

    def __init__(self, delay_first_read: bool = False) -> None:
        self._lock = threading.Lock()
        self.is_private = False
        self._delay_first_read = delay_first_read
        self.read_started = threading.Event()
        self.release_read = threading.Event()

    def make_private(self) -> None:
        with self._lock:
            self.is_private = True

    def __call__(self, post_id: int, viewer_id: int | None) -> PostEntity | None:
        with self._lock:
            is_private = self.is_private
            delay_read = self._delay_first_read
            self._delay_first_read = False

        entity = (
            None
            if is_private and viewer_id != 1
            else PostEntity(
                id=post_id,
                title="Vote update",
                content="Public before privacy change",
                author="owner",
                upvotes=1,
                downvotes=0,
                owner_id=1,
                is_private=is_private,
            )
        )
        if delay_read:
            self.read_started.set()
            if not self.release_read.wait(timeout=3):
                raise TimeoutError("test did not release the delayed post snapshot")
        return entity


def _posts_repository(snapshots: _PostSnapshots | None = None) -> MagicMock:
    """A posts repository whose viewer reads come from `snapshots`."""
    repository = create_autospec(PostsRepository, instance=True)
    repository.get_for_viewer.side_effect = snapshots or _PostSnapshots()
    return repository


async def _wait_for_worker_cleanup(events: PostEvents) -> None:
    for _ in range(20):
        if not events._tasks and not events._connections:
            return
        await asyncio.sleep(0)
    assert not events._tasks
    assert not events._connections


def test_post_updates_remain_ordered_across_a_delayed_snapshot_and_privacy_removal():
    async def run() -> None:
        events = PostEvents()
        websocket = _Socket()
        snapshots = _PostSnapshots(delay_first_read=True)
        repository = _posts_repository(snapshots)
        await events.connect(websocket, 2, None, _auth_repository())

        try:
            events.receive("post.updated", 7, repository)
            assert await asyncio.to_thread(snapshots.read_started.wait, 1)
            snapshots.make_private()
            events.receive("post.updated", 7, repository)
            snapshots.release_read.set()

            earlier_vote = await asyncio.wait_for(websocket.messages.get(), timeout=2)
            final_visibility = await asyncio.wait_for(
                websocket.messages.get(), timeout=2
            )

            assert earlier_vote["type"] == "post.updated"
            post = earlier_vote["post"]
            assert isinstance(post, dict)
            assert post["upvotes"] == 1
            assert final_visibility == {"type": "post.removed", "post_id": 7}
        finally:
            snapshots.release_read.set()
            events.disconnect(websocket)
            await _wait_for_worker_cleanup(events)

    asyncio.run(run())


def test_invalidated_websocket_session_closes_and_cleans_up_worker():
    async def run() -> None:
        events = PostEvents()
        websocket = _Socket()
        auth_repository = _auth_repository()
        await events.connect(websocket, 2, "session-hash", auth_repository)
        auth_repository.get_user_for_session.return_value = None

        events.receive("post.updated", 7, _posts_repository())
        await asyncio.wait_for(websocket.closed.wait(), timeout=2)
        await _wait_for_worker_cleanup(events)

        assert websocket.close_code == 1008
        assert websocket.messages.empty()

    asyncio.run(run())


def test_reload_clients_close_sockets_to_request_a_fresh_snapshot():
    async def run() -> None:
        events = PostEvents()
        websocket = _Socket()
        await events.connect(websocket, 2, None, _auth_repository())

        events.reload_clients(_posts_repository())
        await asyncio.wait_for(websocket.closed.wait(), timeout=2)
        await _wait_for_worker_cleanup(events)

        assert websocket.close_code == 1012

    asyncio.run(run())


def test_shutdown_closes_sockets_and_cleans_up_workers():
    async def run() -> None:
        events = PostEvents()
        websocket = _Socket()
        await events.connect(websocket, 2, None, _auth_repository())

        await events.shutdown()

        assert websocket.close_code == 1001
        assert not events._connections
        assert not events._tasks

    asyncio.run(run())


def test_postgres_notification_reaches_only_websocket_viewers_with_access(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def run() -> None:
        events = PostEvents()
        owner_socket = _Socket()
        other_socket = _Socket()
        repository = _posts_repository()
        private_post = PostEntity(
            id=7,
            title="Private post",
            content="Only the owner can see this",
            author="owner",
            upvotes=0,
            downvotes=0,
            owner_id=1,
            is_private=True,
        )
        repository.get_for_viewer.side_effect = lambda _post_id, viewer_id: (
            private_post if viewer_id == 1 else None
        )
        await events.connect(owner_socket, 1, None, _auth_repository())
        await events.connect(other_socket, 2, None, _auth_repository())

        connection = MagicMock()
        connection.notifies.return_value = iter(
            [
                SimpleNamespace(
                    payload=json.dumps({"event_type": "post.updated", "post_id": 7})
                )
            ]
        )
        connect = MagicMock()
        connect.return_value.__enter__.return_value = connection
        monkeypatch.setattr(post_event_bus.psycopg, "connect", connect)
        monkeypatch.setattr(
            post_event_bus, "get_database_url", lambda: "postgresql://db"
        )
        stop_event = Event()
        ready_event = Event()

        def dispatch(event_type: str, post_id: int) -> None:
            events.receive(event_type, post_id, repository)
            stop_event.set()

        listener = Thread(
            target=post_event_bus.listen_for_post_events,
            args=(dispatch, stop_event, ready_event),
        )
        listener.start()
        try:
            assert await asyncio.to_thread(ready_event.wait, 1)
            owner_event, other_event = await asyncio.wait_for(
                asyncio.gather(
                    owner_socket.messages.get(), other_socket.messages.get()
                ),
                timeout=2,
            )
            assert owner_event["type"] == "post.updated"
            owner_payload = owner_event["post"]
            assert isinstance(owner_payload, dict)
            assert owner_payload["is_private"] is True
            assert other_event == {"type": "post.removed", "post_id": 7}
        finally:
            stop_event.set()
            listener.join(timeout=3)
            events.disconnect(owner_socket)
            events.disconnect(other_socket)
            await _wait_for_worker_cleanup(events)
        assert not listener.is_alive()

    asyncio.run(run())


def test_disconnected_websocket_transport_is_logged_and_worker_is_removed(caplog):
    async def run() -> None:
        events = PostEvents()
        websocket = _Socket(fail_on_send=True)
        await events.connect(websocket, 2, None, _auth_repository())
        events.receive("post.updated", 7, _posts_repository())
        await asyncio.wait_for(websocket.send_attempted.wait(), timeout=2)
        await _wait_for_worker_cleanup(events)

    asyncio.run(run())

    assert any(
        "WebSocket transport disconnected" in record.message
        for record in caplog.records
    )


def test_websocket_handshake_does_not_block_event_loop_during_session_lookup(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class BlockingSessionLookup:
        def __init__(self) -> None:
            self.lookup_started = threading.Event()
            self.release_lookup = threading.Event()
            self.lookup_finished = threading.Event()

        def __call__(self, token_hash: str) -> AccountEntity | None:
            self.lookup_started.set()
            try:
                if not self.release_lookup.wait(timeout=3):
                    raise TimeoutError("test did not release the auth lookup")
                return AccountEntity(id=2, username="viewer") if token_hash else None
            finally:
                self.lookup_finished.set()

    async def run() -> None:
        lookup = BlockingSessionLookup()
        auth_repository = _auth_repository()
        auth_repository.get_user_for_session.side_effect = lookup
        connected: dict[str, object] = {}

        async def connect(
            _events: PostEvents,
            _websocket: WebSocket,
            user_id: int | None,
            session_hash: str | None,
            repository: AuthRepository,
        ) -> None:
            await _websocket.accept()
            connected.update(
                user_id=user_id,
                session_hash=session_hash,
                repository=repository,
            )

        monkeypatch.setattr(PostEvents, "connect", connect)

        handshake = asyncio.create_task(
            posts_websocket_controller.posts_websocket(
                _Socket([(b"cookie", b"belief_session=raw-session-token")]),
                auth_repository,
                get_resolve_session_usecase(auth_repository),
            )
        )
        try:
            assert await asyncio.to_thread(lookup.lookup_started.wait, 1)
            heartbeat = asyncio.Event()

            async def run_heartbeat() -> None:
                await asyncio.sleep(0)
                heartbeat.set()

            await asyncio.wait_for(run_heartbeat(), timeout=1)
            assert heartbeat.is_set()
            assert not lookup.lookup_finished.is_set()
        finally:
            lookup.release_lookup.set()
            await asyncio.wait_for(handshake, timeout=2)

        assert connected["user_id"] == 2
        assert connected["repository"] is auth_repository

    asyncio.run(run())
