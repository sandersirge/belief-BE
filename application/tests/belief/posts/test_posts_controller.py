"""HTTP integration tests for the posts endpoints and the live post feed.

AI assistance: developed by Georg Lumila and Ralf Andreas Vendel with GitHub
Copilot (auto mode, GPT-6) assisting, then reviewed and tested by the team. The
database-outage test added by Sander Sirge with GitHub Copilot (Claude Opus 5.5,
Dec 2026). The `cast-vote` span tests added by Ralf Andreas Vendel with Claude
(Anthropic, Dec 2026). The paging tests added by Sander Sirge with Claude Code
(Claude Opus 5.5, Dec 2026). See README.md#ai-usage.
"""

import time
from typing import Any
from unittest.mock import MagicMock

import psycopg
import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from adapter.db.beliefdb.auth.entity.account_entity import AccountEntity
from adapter.db.beliefdb.posts.entity.post_entity import PostEntity
from application.belief_application import app
from testsupport.http import SignIn
from testsupport.metrics import RecordedMetrics
from testsupport.repositories import MakePost
from testsupport.traces import RecordedSpans

OWNER = AccountEntity(id=1, username="test_user")
OTHER = AccountEntity(id=2, username="other_user")
ORIGIN = {"Origin": "http://localhost:4200"}
PNG_BYTES = b"\x89PNG\r\n\x1a\nfake-image-bytes"


@pytest.fixture
def owner(client: TestClient, sign_in: SignIn) -> TestClient:
    """The signed-in post owner's client."""
    sign_in(client, OWNER)
    return client


@pytest.fixture
def other(sign_in: SignIn) -> TestClient:
    """A second, independently signed-in browser."""
    other_client = TestClient(app)
    sign_in(other_client, OTHER)
    return other_client


@pytest.fixture
def echo_create(posts_repository: MagicMock) -> None:
    """Make `create_post` return a row built from exactly what it was given."""

    def create_post(**fields: Any) -> PostEntity:
        return PostEntity(id=1, upvotes=0, downvotes=0, **fields)

    posts_repository.create_post.side_effect = create_post


@pytest.mark.usefixtures("echo_create")
def test_create_post_stores_the_account_as_owner_and_author(
    owner: TestClient, posts_repository: MagicMock
):
    response = owner.post(
        "/posts", data={"title": "  Title  ", "content": "Hello", "author": "Ralf"}
    )

    assert response.status_code == 201
    body = response.json()
    assert (body["title"], body["author"], body["is_owner"]) == (
        "Title",
        "test_user",
        True,
    )
    assert body["image_url"] is None
    posts_repository.create_post.assert_called_once_with(
        title="Title",
        content="Hello",
        author="test_user",
        image_path=None,
        owner_id=1,
        is_anonymous=False,
    )


@pytest.mark.usefixtures("echo_create")
def test_create_post_can_hide_the_account_username(
    owner: TestClient, posts_repository: MagicMock
):
    response = owner.post(
        "/posts",
        data={"title": "Title", "content": "Hello", "is_anonymous": "true"},
    )

    assert response.status_code == 201
    assert response.json()["author"] == "anonymous"
    assert response.json()["is_anonymous"] is True
    assert posts_repository.create_post.call_args.kwargs["owner_id"] == 1


@pytest.mark.usefixtures("echo_create")
def test_post_markup_like_text_is_returned_as_plain_json_text(
    owner: TestClient, posts_repository: MagicMock
):
    title = "<script>alert(1)</script>"
    content = '<img src=x onerror="alert(1)">'
    posts_repository.get_for_viewer.return_value = PostEntity(
        id=1,
        title=title,
        content=content,
        author=OWNER.username,
        upvotes=0,
        downvotes=0,
        owner_id=OWNER.id,
    )

    with owner.websocket_connect("/ws/posts", headers=ORIGIN) as websocket:
        response = owner.post("/posts", data={"title": title, "content": content})
        event = websocket.receive_json()

    assert response.status_code == 201
    assert response.headers["content-type"].startswith("application/json")
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.json()["title"] == title
    assert response.json()["content"] == content
    assert event["type"] == "post.created"
    assert event["post"]["title"] == title
    assert event["post"]["content"] == content


def test_visitors_can_browse_without_owner_or_vote_data(
    client: TestClient, posts_repository: MagicMock, make_post: MakePost
):
    posts_repository.list_posts.return_value = [make_post(owner_id=1)]

    response = client.get("/posts")

    assert response.status_code == 200
    assert [(post["is_owner"], post["user_vote"]) for post in response.json()] == [
        (False, None)
    ]
    posts_repository.list_posts.assert_called_once_with("", 21, None)


def test_database_outage_answers_503_instead_of_500(
    client: TestClient, posts_repository: MagicMock
):
    posts_repository.list_posts.side_effect = psycopg.OperationalError(
        "connection refused"
    )

    response = client.get("/posts")

    assert response.status_code == 503
    assert response.headers["Retry-After"] == "5"


def test_signed_in_feed_is_listed_for_the_account(
    owner: TestClient, posts_repository: MagicMock, make_post: MakePost
):
    posts_repository.list_posts.return_value = [
        make_post(id=2, owner_id=1, is_private=True, user_vote="up"),
        make_post(id=1, owner_id=2),
    ]

    feed = owner.get("/posts").json()

    assert [(post["id"], post["is_owner"]) for post in feed] == [(2, True), (1, False)]
    assert feed[0]["user_vote"] == "up"
    posts_repository.list_posts.assert_called_once_with("1", 21, None)


def test_last_page_has_no_next_cursor(
    client: TestClient, posts_repository: MagicMock, make_post: MakePost
):
    posts_repository.list_posts.return_value = [make_post(id=1)]

    response = client.get("/posts", headers=ORIGIN)

    assert response.status_code == 200
    assert "x-next-cursor" not in response.headers


def test_a_full_page_returns_the_next_cursor_and_it_reads_the_next_page(
    client: TestClient, posts_repository: MagicMock, make_post: MakePost
):
    posts_repository.list_posts.return_value = [
        make_post(id=3),
        make_post(id=2),
        make_post(id=1),
    ]

    first = client.get("/posts", params={"limit": 2}, headers=ORIGIN)

    assert [post["id"] for post in first.json()] == [3, 2]
    next_cursor = first.headers["x-next-cursor"]
    # The frontend reads the header across origins in local development.
    assert "x-next-cursor" in first.headers["access-control-expose-headers"].lower()

    posts_repository.list_posts.reset_mock()
    posts_repository.list_posts.return_value = [make_post(id=1)]
    second = client.get("/posts", params={"limit": 2, "cursor": next_cursor})

    assert [post["id"] for post in second.json()] == [1]
    posts_repository.list_posts.assert_called_once_with("", 3, 2)
    assert "x-next-cursor" not in second.headers


# The second is the base64 of a bare id, without the cursor's `id:` prefix.
@pytest.mark.parametrize("cursor", ["garbage", "NDI"])
def test_an_invalid_cursor_answers_400(
    client: TestClient, posts_repository: MagicMock, cursor: str
):
    response = client.get("/posts", params={"cursor": cursor})

    assert response.status_code == 400
    assert response.json()["detail"] == "Invalid cursor"
    posts_repository.list_posts.assert_not_called()


@pytest.mark.parametrize(
    "params", [{"limit": 0}, {"limit": 101}, {"cursor": "x" * 201}]
)
def test_out_of_range_paging_parameters_answer_422(
    client: TestClient, posts_repository: MagicMock, params: dict[str, object]
):
    assert client.get("/posts", params=params).status_code == 422
    posts_repository.list_posts.assert_not_called()


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("post", "/posts"),
        ("post", "/posts/1/upvote"),
        ("post", "/posts/1/downvote"),
        ("patch", "/posts/1/privacy"),
    ],
)
def test_mutations_require_login(
    client: TestClient, posts_repository: MagicMock, method: str, path: str
):
    kwargs: dict[str, Any] = (
        {"json": {"is_private": True}}
        if method == "patch"
        else {"data": {"title": "Title", "content": "Visitor post"}}
    )

    assert getattr(client, method)(path, **kwargs).status_code == 401
    assert not posts_repository.method_calls


def test_untrusted_origin_is_rejected_for_cookie_authenticated_mutations(
    owner: TestClient, posts_repository: MagicMock
):
    response = owner.post(
        "/posts",
        data={"title": "Title", "content": "Cross-origin"},
        headers={"Origin": "https://attacker.example"},
    )

    assert response.status_code == 403
    posts_repository.create_post.assert_not_called()


@pytest.mark.parametrize(
    ("direction", "counts"), [("upvote", (1, 0)), ("downvote", (0, 1))]
)
def test_vote_returns_the_voters_own_vote_without_a_refetch(
    owner: TestClient,
    posts_repository: MagicMock,
    make_post: MakePost,
    recorded_metrics: RecordedMetrics,
    direction: str,
    counts: tuple[int, int],
):
    user_vote = "up" if direction == "upvote" else "down"
    getattr(posts_repository, direction).return_value = make_post(
        upvotes=counts[0], downvotes=counts[1], user_vote=user_vote
    )

    response = owner.post(f"/posts/1/{direction}")

    assert response.status_code == 200
    body = response.json()
    assert (body["upvotes"], body["downvotes"], body["user_vote"]) == (
        *counts,
        user_vote,
    )
    getattr(posts_repository, direction).assert_called_once_with(1, "1")
    posts_repository.list_posts.assert_not_called()
    assert recorded_metrics.value("belief.votes", direction=user_vote) == 1


@pytest.mark.parametrize("direction", ["upvote", "downvote"])
def test_vote_on_a_missing_or_hidden_post_returns_404(
    owner: TestClient,
    posts_repository: MagicMock,
    recorded_metrics: RecordedMetrics,
    direction: str,
):
    getattr(posts_repository, direction).return_value = None

    assert owner.post(f"/posts/999999/{direction}").status_code == 404
    assert recorded_metrics.value("belief.votes", direction=direction[:-4]) == 0


def test_owner_can_change_privacy(
    owner: TestClient, posts_repository: MagicMock, make_post: MakePost
):
    posts_repository.set_privacy.return_value = make_post(owner_id=1, is_private=True)

    response = owner.patch("/posts/1/privacy", json={"is_private": True})

    assert response.status_code == 200
    assert response.json()["is_private"] is True
    posts_repository.set_privacy.assert_called_once_with(1, 1, True)


def test_privacy_change_on_a_post_hidden_from_the_caller_is_404(
    other: TestClient, posts_repository: MagicMock
):
    posts_repository.set_privacy.return_value = None
    posts_repository.get_for_viewer.return_value = None

    response = other.patch("/posts/1/privacy", json={"is_private": False})

    assert response.status_code == 404


def test_non_owner_cannot_change_privacy_of_a_public_post(
    other: TestClient, posts_repository: MagicMock, make_post: MakePost
):
    posts_repository.set_privacy.return_value = None
    posts_repository.get_for_viewer.return_value = make_post(owner_id=1)

    response = other.patch("/posts/1/privacy", json={"is_private": True})

    assert response.status_code == 403
    assert response.json()["detail"] == "Only the post owner may change privacy"


@pytest.mark.usefixtures("echo_create")
def test_create_post_with_image_saves_it_and_returns_its_url(
    owner: TestClient,
    posts_repository: MagicMock,
    recorded_metrics: RecordedMetrics,
    tmp_path,
):
    response = owner.post(
        "/posts",
        data={"title": "Title", "content": "Hello"},
        files={"image": ("untrusted.html", PNG_BYTES, "image/png")},
    )

    assert response.status_code == 201
    assert response.json()["image_url"].endswith(".png")
    image_path = posts_repository.create_post.call_args.kwargs["image_path"]
    assert (tmp_path / image_path).read_bytes() == PNG_BYTES
    size = recorded_metrics.histogram(
        "belief.post.image.size", content_type="image/png"
    )
    assert size is not None
    assert (size.count, size.sum) == (1, len(PNG_BYTES))


@pytest.mark.usefixtures("echo_create")
def test_create_post_allows_image_only(owner: TestClient):
    response = owner.post(
        "/posts",
        data={"title": "Title"},
        files={"image": ("test.png", PNG_BYTES, "image/png")},
    )

    assert response.status_code == 201
    assert response.json()["content"] == ""
    assert response.json()["image_url"] is not None


@pytest.mark.usefixtures("echo_create")
def test_create_post_allows_title_at_max_length(owner: TestClient):
    response = owner.post("/posts", data={"title": "a" * 75, "content": "Hello"})

    assert response.status_code == 201
    assert response.json()["title"] == "a" * 75


@pytest.mark.parametrize(
    ("data", "files", "status", "detail"),
    [
        ({"title": "   ", "content": "Hello"}, None, 400, "Title is required"),
        (
            {"title": "a" * 76, "content": "Hello"},
            None,
            400,
            "Title must be at most 75 characters",
        ),
        ({"title": "Title"}, None, 400, "Either content or an image is required"),
        (
            {"title": "Title", "content": "Hello"},
            {"image": ("test.txt", b"not an image", "text/plain")},
            400,
            "Unsupported image type",
        ),
        (
            {"title": "Title", "content": "Hello"},
            {"image": ("attack.png", b"<script>alert(1)</script>", "image/png")},
            400,
            "Image content does not match its declared type",
        ),
        (
            {"title": "Title", "content": "Hello"},
            {"image": ("large.png", b"x" * (10 * 1024 * 1024 + 1), "image/png")},
            413,
            "Image must be 10 MiB or smaller",
        ),
    ],
)
def test_create_post_rejects_invalid_input_before_storing_anything(
    owner: TestClient,
    posts_repository: MagicMock,
    data: dict[str, str],
    files: dict[str, tuple[str, bytes, str]] | None,
    status: int,
    detail: str,
):
    response = owner.post("/posts", data=data, files=files)

    assert response.status_code == status
    assert response.json()["detail"] == detail
    posts_repository.create_post.assert_not_called()


def test_post_images_are_served_only_when_their_post_is_visible(
    owner: TestClient, posts_repository: MagicMock, tmp_path
):
    (tmp_path / "posts").mkdir()
    (tmp_path / "posts" / "private.png").write_bytes(b"image-bytes")

    posts_repository.can_view_image.return_value = False
    assert owner.get("/uploads/posts/private.png").status_code == 404

    posts_repository.can_view_image.return_value = True
    response = owner.get("/uploads/posts/private.png")
    assert response.status_code == 200
    assert response.content == b"image-bytes"
    assert response.headers["cache-control"] == "private, no-store"
    assert response.headers["content-type"] == "image/png"
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["content-security-policy"] == "default-src 'none'; sandbox"
    posts_repository.can_view_image.assert_called_with("posts/private.png", 1)


def test_legacy_html_upload_is_not_served_as_html(
    owner: TestClient, posts_repository: MagicMock, tmp_path
):
    (tmp_path / "posts").mkdir()
    (tmp_path / "posts" / "legacy.html").write_text(
        "<script>alert(1)</script>", encoding="utf-8"
    )
    posts_repository.can_view_image.return_value = True

    response = owner.get("/uploads/posts/legacy.html")

    assert response.status_code == 404
    assert "text/html" not in response.headers.get("content-type", "")


def test_visible_image_without_a_file_on_disk_is_404(
    client: TestClient, posts_repository: MagicMock
):
    posts_repository.can_view_image.return_value = True

    assert client.get("/uploads/posts/missing.png").status_code == 404
    posts_repository.can_view_image.assert_called_once_with("posts/missing.png", None)


@pytest.mark.usefixtures("echo_create")
def test_websocket_shapes_each_event_for_its_viewer(
    owner: TestClient,
    other: TestClient,
    posts_repository: MagicMock,
    make_post: MakePost,
):
    post = {"current": make_post(owner_id=1)}

    def get_for_viewer(_post_id: int, viewer_id: int | None) -> PostEntity | None:
        entity = post["current"]
        if entity.is_private and viewer_id != entity.owner_id:
            return None
        return entity

    posts_repository.get_for_viewer.side_effect = get_for_viewer
    posts_repository.upvote.return_value = make_post(owner_id=1, upvotes=1)
    posts_repository.set_privacy.return_value = make_post(owner_id=1, is_private=True)

    with (
        owner.websocket_connect("/ws/posts", headers=ORIGIN) as owner_socket,
        other.websocket_connect("/ws/posts", headers=ORIGIN) as other_socket,
    ):
        owner.post("/posts", data={"title": "Title", "content": "Live post"})
        owner_event = owner_socket.receive_json()
        other_event = other_socket.receive_json()
        assert owner_event["type"] == other_event["type"] == "post.created"
        assert owner_event["post"]["is_owner"] is True
        assert other_event["post"]["is_owner"] is False

        post["current"] = make_post(owner_id=1, upvotes=1)
        owner.post("/posts/1/upvote")
        owner_vote = owner_socket.receive_json()
        other_vote = other_socket.receive_json()
        assert owner_vote["type"] == other_vote["type"] == "post.updated"
        assert owner_vote["post"]["upvotes"] == other_vote["post"]["upvotes"] == 1

        post["current"] = make_post(owner_id=1, is_private=True)
        assert (
            owner.patch("/posts/1/privacy", json={"is_private": True}).status_code
            == 200
        )
        owner_event = owner_socket.receive_json()
        assert owner_event["type"] == "post.updated"
        assert owner_event["post"]["is_private"] is True
        assert other_socket.receive_json() == {"type": "post.removed", "post_id": 1}


def test_open_websocket_gauge_tracks_connects_and_disconnects(
    owner: TestClient, other: TestClient, recorded_metrics: RecordedMetrics
):
    gauge = "belief.websocket.connections"
    with (
        owner.websocket_connect("/ws/posts", headers=ORIGIN),
        other.websocket_connect("/ws/posts", headers=ORIGIN),
    ):
        assert recorded_metrics.value(gauge) == 2

    for _ in range(50):
        if recorded_metrics.value(gauge) == 0:
            break
        time.sleep(0.01)
    assert recorded_metrics.value(gauge) == 0


def test_websocket_rejects_untrusted_origins(
    client: TestClient, recorded_metrics: RecordedMetrics
):
    with (
        pytest.raises(WebSocketDisconnect) as closed,
        client.websocket_connect(
            "/ws/posts", headers={"Origin": "https://attacker.example"}
        ) as websocket,
    ):
        websocket.receive_json()

    assert closed.value.code == 1008
    assert recorded_metrics.value("belief.websocket.connections") == 0


@pytest.mark.usefixtures("echo_create")
def test_websocket_is_closed_after_its_session_is_revoked(
    owner: TestClient,
    other: TestClient,
    posts_repository: MagicMock,
    make_post: MakePost,
):
    posts_repository.get_for_viewer.return_value = make_post()

    with owner.websocket_connect("/ws/posts", headers=ORIGIN) as websocket:
        assert owner.post("/auth/logout").status_code == 204
        other.post("/posts", data={"title": "Title", "content": "Update"})
        with pytest.raises(WebSocketDisconnect):
            websocket.receive_json()


@pytest.mark.parametrize(
    ("direction", "user_vote", "result"),
    [
        ("upvote", "up", "recorded"),
        ("upvote", None, "removed"),
        ("downvote", "down", "recorded"),
    ],
)
def test_vote_is_traced_as_a_cast_vote_span(
    owner: TestClient,
    posts_repository: MagicMock,
    make_post: MakePost,
    recorded_spans: RecordedSpans,
    direction: str,
    user_vote: str | None,
    result: str,
):
    getattr(posts_repository, direction).return_value = make_post(user_vote=user_vote)

    assert owner.post(f"/posts/1/{direction}").status_code == 200

    [span] = recorded_spans.named("cast-vote")
    assert dict(span.attributes or {}) == {
        "post.id": 1,
        "vote.direction": direction[:-4],
        "vote.result": result,
    }


def test_vote_on_a_missing_post_is_traced_as_not_found(
    owner: TestClient, posts_repository: MagicMock, recorded_spans: RecordedSpans
):
    posts_repository.upvote.return_value = None

    assert owner.post("/posts/999999/upvote").status_code == 404

    [span] = recorded_spans.named("cast-vote")
    assert (span.attributes or {})["vote.result"] == "not_found"
