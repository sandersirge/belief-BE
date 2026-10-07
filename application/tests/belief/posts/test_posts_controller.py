from fastapi.testclient import TestClient

from application.belief_application import app

client = TestClient(app)


def test_create_post_endpoint_returns_created_post():
    response = client.post(
        "/posts", data={"title": "Title", "content": "Hello", "author": "Ralf"}
    )
    assert response.status_code == 201
    assert response.json()["title"] == "Title"
    assert response.json()["content"] == "Hello"
    assert response.json()["author"] == "Ralf"
    assert response.json()["image_url"] is None


def test_create_post_endpoint_defaults_to_anonymous():
    response = client.post("/posts", data={"title": "Title", "content": "Hello"})
    assert response.status_code == 201
    assert response.json()["author"] == "anonymous"


def test_list_posts_endpoint_returns_created_posts():
    client.post("/posts", data={"title": "Title", "content": "List me"})
    response = client.get("/posts")
    assert response.status_code == 200
    assert isinstance(response.json(), list)
    assert any(post["content"] == "List me" for post in response.json())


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
