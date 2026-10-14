import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from application.belief_application import app

client = TestClient(app)


@pytest.fixture(autouse=True)
def _authenticated_client(_fake_posts_usecases):
    client.cookies.clear()
    response = client.post(
        "/auth/register",
        json={"username": "test_user", "password": "GoodPass1!"},
    )
    assert response.status_code == 201


def test_create_post_endpoint_returns_created_post():
    response = client.post(
        "/posts",
        data={"title": "Title", "content": "Hello", "author": "Ralf"},
    )
    assert response.status_code == 201
    assert response.json()["title"] == "Title"
    assert response.json()["content"] == "Hello"
    assert response.json()["author"] == "test_user"
    assert response.json()["is_owner"] is True
    assert response.json()["image_url"] is None


def test_create_post_endpoint_defaults_to_account_username():
    response = client.post("/posts", data={"title": "Title", "content": "Hello"})
    assert response.status_code == 201
    assert response.json()["author"] == "test_user"


def test_create_post_endpoint_can_hide_the_account_username():
    response = client.post(
        "/posts",
        data={"title": "Title", "content": "Hello", "is_anonymous": "true"},
    )
    assert response.status_code == 201
    assert response.json()["author"] == "anonymous"
    assert response.json()["is_anonymous"] is True


def test_list_posts_endpoint_returns_created_posts():
    client.post("/posts", data={"title": "Title", "content": "List me"})
    response = client.get("/posts")
    assert response.status_code == 200
    assert isinstance(response.json(), list)
    assert any(post["content"] == "List me" for post in response.json())


def test_public_posts_remain_browsable_but_mutations_require_login():
    created = client.post("/posts", data={"title": "Title", "content": "Public"}).json()
    client.cookies.clear()

    visitor_feed = client.get("/posts")
    assert visitor_feed.status_code == 200
    visitor_post = next(
        post for post in visitor_feed.json() if post["id"] == created["id"]
    )
    assert visitor_post["is_owner"] is False
    assert visitor_post["user_vote"] is None
    assert client.post(f"/posts/{created['id']}/upvote").status_code == 401
    assert (
        client.post(
            "/posts", data={"title": "Title", "content": "Visitor post"}
        ).status_code
        == 401
    )


def test_private_posts_are_visible_only_to_their_owner_and_owner_can_change_privacy():
    owner_post = client.post(
        "/posts",
        data={"title": "Title", "content": "Private thoughts", "is_anonymous": "true"},
    ).json()
    made_private = client.patch(
        f"/posts/{owner_post['id']}/privacy", json={"is_private": True}
    )
    assert made_private.status_code == 200
    assert made_private.json()["is_private"] is True

    other_client = TestClient(app)
    registration = other_client.post(
        "/auth/register",
        json={"username": "other_user", "password": "OtherPass1!"},
    )
    assert registration.status_code == 201
    other_feed = other_client.get("/posts").json()
    assert all(post["id"] != owner_post["id"] for post in other_feed)
    assert (
        other_client.patch(
            f"/posts/{owner_post['id']}/privacy", json={"is_private": False}
        ).status_code
        == 404
    )
    assert other_client.post(f"/posts/{owner_post['id']}/upvote").status_code == 404
    assert client.get("/posts").json()[0]["author"] == "anonymous"
    assert client.get("/posts").json()[0]["is_owner"] is True

    public_again = client.patch(
        f"/posts/{owner_post['id']}/privacy", json={"is_private": False}
    )
    assert public_again.status_code == 200
    assert any(
        post["id"] == owner_post["id"] for post in other_client.get("/posts").json()
    )


def test_non_owner_cannot_change_privacy_of_a_public_post():
    created = client.post("/posts", data={"title": "Title", "content": "Public"}).json()

    other_client = TestClient(app)
    registration = other_client.post(
        "/auth/register",
        json={"username": "other_user", "password": "OtherPass1!"},
    )
    assert registration.status_code == 201

    response = other_client.patch(
        f"/posts/{created['id']}/privacy", json={"is_private": True}
    )
    assert response.status_code == 403

    stored = next(
        post for post in client.get("/posts").json() if post["id"] == created["id"]
    )
    assert stored["is_private"] is False


def test_vote_toggle_and_direction_switch_are_account_based():
    created = client.post(
        "/posts", data={"title": "Title", "content": "Vote me"}
    ).json()
    up = client.post(f"/posts/{created['id']}/upvote").json()
    assert (up["upvotes"], up["downvotes"], up["user_vote"]) == (1, 0, "up")

    switched = client.post(f"/posts/{created['id']}/downvote").json()
    assert (switched["upvotes"], switched["downvotes"], switched["user_vote"]) == (
        0,
        1,
        "down",
    )

    removed = client.post(f"/posts/{created['id']}/downvote").json()
    assert (removed["upvotes"], removed["downvotes"], removed["user_vote"]) == (
        0,
        0,
        None,
    )


def test_untrusted_origin_is_rejected_for_cookie_authenticated_mutations():
    response = client.post(
        "/posts",
        data={"title": "Title", "content": "Cross-origin"},
        headers={"Origin": "https://attacker.example"},
    )
    assert response.status_code == 403


def test_websocket_receives_new_posts_without_exposing_private_posts():
    other_client = TestClient(app)
    other_client.post(
        "/auth/register",
        json={"username": "other_user", "password": "OtherPass1!"},
    )
    with (
        client.websocket_connect(
            "/ws/posts", headers={"Origin": "http://localhost:4200"}
        ) as owner_socket,
        other_client.websocket_connect(
            "/ws/posts", headers={"Origin": "http://localhost:4200"}
        ) as other_socket,
    ):
        public = client.post(
            "/posts", data={"title": "Title", "content": "Live post"}
        ).json()
        owner_event = owner_socket.receive_json()
        other_event = other_socket.receive_json()
        assert owner_event["type"] == other_event["type"] == "post.created"
        assert owner_event["post"]["id"] == other_event["post"]["id"] == public["id"]
        assert owner_event["post"]["is_owner"] is True
        assert other_event["post"]["is_owner"] is False
        client.post(f"/posts/{public['id']}/upvote")
        owner_vote = owner_socket.receive_json()
        other_vote = other_socket.receive_json()
        assert owner_vote["type"] == other_vote["type"] == "post.updated"
        assert owner_vote["post"]["upvotes"] == other_vote["post"]["upvotes"] == 1
        assert owner_vote["post"]["user_vote"] == "up"
        assert other_vote["post"]["user_vote"] is None

        private = client.post(
            "/posts", data={"title": "Title", "content": "Private live post"}
        ).json()
        assert owner_socket.receive_json()["post"]["id"] == private["id"]
        assert other_socket.receive_json()["post"]["id"] == private["id"]
        assert (
            client.patch(
                f"/posts/{private['id']}/privacy", json={"is_private": True}
            ).status_code
            == 200
        )
        owner_event = owner_socket.receive_json()
        other_event = other_socket.receive_json()
        assert owner_event["type"] == "post.updated"
        assert owner_event["post"]["is_private"] is True
        assert other_event == {
            "type": "post.removed",
            "post_id": private["id"],
        }


def test_private_post_image_is_not_publicly_accessible():
    created = client.post(
        "/posts",
        data={"title": "Title", "content": "Private image"},
        files={"image": ("private.png", b"image-bytes", "image/png")},
    ).json()
    assert (
        client.patch(
            f"/posts/{created['id']}/privacy", json={"is_private": True}
        ).status_code
        == 200
    )
    image_path = created["image_url"].split("/uploads/", maxsplit=1)[1]

    other_client = TestClient(app)
    other_client.post(
        "/auth/register",
        json={"username": "other_user", "password": "OtherPass1!"},
    )
    assert other_client.get(f"/uploads/{image_path}").status_code == 404
    assert client.get(f"/uploads/{image_path}").status_code == 200


def test_websocket_is_closed_after_its_session_is_revoked():
    other_client = TestClient(app)
    other_client.post(
        "/auth/register",
        json={"username": "other_user", "password": "OtherPass1!"},
    )
    with client.websocket_connect(
        "/ws/posts", headers={"Origin": "http://localhost:4200"}
    ) as websocket:
        assert client.post("/auth/logout").status_code == 204
        other_client.post("/posts", data={"title": "Title", "content": "Update"})
        with pytest.raises(WebSocketDisconnect):
            websocket.receive_json()


def test_upvote_endpoint_increments_upvotes():
    created = client.post(
        "/posts", data={"title": "Title", "content": "Upvote me"}
    ).json()
    response = client.post(f"/posts/{created['id']}/upvote")
    assert response.status_code == 200
    assert response.json()["upvotes"] == 1


def test_upvote_endpoint_returns_the_voters_own_vote_without_a_refetch():
    created = client.post(
        "/posts", data={"title": "Title", "content": "Upvote me"}
    ).json()
    response = client.post(f"/posts/{created['id']}/upvote")
    assert response.json()["user_vote"] == "up"


def test_upvote_endpoint_missing_post_returns_404():
    response = client.post("/posts/999999/upvote")
    assert response.status_code == 404


def test_downvote_endpoint_increments_downvotes():
    created = client.post(
        "/posts", data={"title": "Title", "content": "Downvote me"}
    ).json()
    response = client.post(f"/posts/{created['id']}/downvote")
    assert response.status_code == 200
    assert response.json()["downvotes"] == 1


def test_downvote_endpoint_returns_the_voters_own_vote_without_a_refetch():
    created = client.post(
        "/posts", data={"title": "Title", "content": "Downvote me"}
    ).json()
    response = client.post(f"/posts/{created['id']}/downvote")
    assert response.json()["user_vote"] == "down"


def test_downvote_endpoint_missing_post_returns_404():
    response = client.post("/posts/999999/downvote")
    assert response.status_code == 404


def test_create_post_endpoint_with_image_returns_image_url():
    response = client.post(
        "/posts",
        data={"title": "Title", "content": "Hello", "author": "Ralf"},
        files={"image": ("test.png", b"fake-image-bytes", "image/png")},
    )
    assert response.status_code == 201
    assert response.json()["image_url"] is not None
    assert response.json()["image_url"].endswith(".png")


def test_create_post_endpoint_rejects_image_larger_than_10_mib():
    response = client.post(
        "/posts",
        data={"title": "Title", "content": "Hello"},
        files={"image": ("large.png", b"x" * (10 * 1024 * 1024 + 1), "image/png")},
    )
    assert response.status_code == 413
    assert response.json()["detail"] == "Image must be 10 MiB or smaller"


def test_create_post_endpoint_rejects_unsupported_image_type():
    response = client.post(
        "/posts",
        data={"title": "Title", "content": "Hello"},
        files={"image": ("test.txt", b"not an image", "text/plain")},
    )
    assert response.status_code == 400


def test_create_post_endpoint_rejects_missing_title():
    response = client.post("/posts", data={"title": "   ", "content": "Hello"})
    assert response.status_code == 400
    assert response.json()["detail"] == "Title is required"


def test_create_post_endpoint_rejects_title_over_max_length():
    response = client.post("/posts", data={"title": "a" * 76, "content": "Hello"})
    assert response.status_code == 400
    assert response.json()["detail"] == "Title must be at most 75 characters"


def test_create_post_endpoint_allows_title_at_max_length():
    response = client.post("/posts", data={"title": "a" * 75, "content": "Hello"})
    assert response.status_code == 201
    assert response.json()["title"] == "a" * 75


def test_create_post_endpoint_rejects_missing_content_and_image():
    response = client.post("/posts", data={"title": "Title"})
    assert response.status_code == 400
    assert response.json()["detail"] == "Either content or an image is required"


def test_create_post_endpoint_allows_image_only():
    response = client.post(
        "/posts",
        data={"title": "Title"},
        files={"image": ("test.png", b"fake-image-bytes", "image/png")},
    )
    assert response.status_code == 201
    assert response.json()["content"] == ""
    assert response.json()["image_url"] is not None
