"""Focused concurrency tests for the authenticated post WebSocket feed."""

import asyncio
import json
import threading

import pytest
from starlette.types import Message, Scope
from starlette.websockets import WebSocket, WebSocketDisconnect

from adapter.db.beliefdb.auth.entity.account_entity import AccountEntity
from adapter.db.beliefdb.auth.repository.in_memory_auth_repository import (
    InMemoryAuthRepository,
)
from adapter.db.beliefdb.posts.entity.post_entity import PostEntity
from adapter.db.beliefdb.posts.repository.in_memory_posts_repository import (
    InMemoryPostsRepository,
)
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


class _AuthRepository(InMemoryAuthRepository):
    def __init__(self, valid: bool = True) -> None:
        super().__init__()
        self.valid = valid

    def get_user_for_session(self, token_hash: str) -> AccountEntity | None:
        return (
            AccountEntity(id=2, username="viewer")
            if token_hash and self.valid
            else None
        )


class _PostsRepository(InMemoryPostsRepository):
    def __init__(self, delay_first_read: bool = False) -> None:
        super().__init__()
        self._lock = threading.Lock()
        self.is_private = False
        self._delay_first_read = delay_first_read
        self.read_started = threading.Event()
        self.release_read = threading.Event()

    def make_private(self) -> None:
        with self._lock:
            self.is_private = True

    def get_for_viewer(self, post_id: int, viewer_id: int | None) -> PostEntity | None:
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
        repository = _PostsRepository(delay_first_read=True)
        await events.connect(websocket, 2, None, _AuthRepository())

        try:
            events.publish("post.updated", 7, repository)
            assert await asyncio.to_thread(repository.read_started.wait, 1)
            repository.make_private()
            events.publish("post.updated", 7, repository)
            repository.release_read.set()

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
            repository.release_read.set()
            events.disconnect(websocket)
            await _wait_for_worker_cleanup(events)

    asyncio.run(run())


def test_invalidated_websocket_session_closes_and_cleans_up_worker():
    async def run() -> None:
        events = PostEvents()
        websocket = _Socket()
        auth_repository = _AuthRepository()
        await events.connect(websocket, 2, "session-hash", auth_repository)
        auth_repository.valid = False

        events.publish("post.updated", 7, _PostsRepository())
        await asyncio.wait_for(websocket.closed.wait(), timeout=2)
        await _wait_for_worker_cleanup(events)

        assert websocket.close_code == 1008
        assert websocket.messages.empty()

    asyncio.run(run())


def test_disconnected_websocket_transport_is_logged_and_worker_is_removed(caplog):
    async def run() -> None:
        events = PostEvents()
        websocket = _Socket(fail_on_send=True)
        await events.connect(websocket, 2, None, _AuthRepository())
        events.publish("post.updated", 7, _PostsRepository())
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
    class BlockingAuthRepository(InMemoryAuthRepository):
        def __init__(self) -> None:
            super().__init__()
            self.lookup_started = threading.Event()
            self.release_lookup = threading.Event()
            self.lookup_finished = threading.Event()

        def get_user_for_session(self, token_hash: str) -> AccountEntity | None:
            self.lookup_started.set()
            try:
                if not self.release_lookup.wait(timeout=3):
                    raise TimeoutError("test did not release the auth lookup")
                return AccountEntity(id=2, username="viewer") if token_hash else None
            finally:
                self.lookup_finished.set()

    async def run() -> None:
        auth_repository = BlockingAuthRepository()
        connected: dict[str, object] = {}

        async def connect(
            _events: PostEvents,
            _websocket: WebSocket,
            user_id: int | None,
            session_hash: str | None,
            repository: InMemoryAuthRepository,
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
            assert await asyncio.to_thread(auth_repository.lookup_started.wait, 1)
            heartbeat = asyncio.Event()

            async def run_heartbeat() -> None:
                await asyncio.sleep(0)
                heartbeat.set()

            await asyncio.wait_for(run_heartbeat(), timeout=1)
            assert heartbeat.is_set()
            assert not auth_repository.lookup_finished.is_set()
        finally:
            auth_repository.release_lookup.set()
            await asyncio.wait_for(handshake, timeout=2)

        assert connected["user_id"] == 2
        assert connected["repository"] is auth_repository

    asyncio.run(run())
