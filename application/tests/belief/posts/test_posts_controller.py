from fastapi.testclient import TestClient

from application.belief_application import app

client = TestClient(app)


def test_create_post_endpoint_returns_created_post():
    response = client.post("/posts", json={"content": "Hello", "author": "Ralf"})
    assert response.status_code == 201
    assert response.json()["content"] == "Hello"
    assert response.json()["author"] == "Ralf"


def test_create_post_endpoint_defaults_to_anonymous():
    response = client.post("/posts", json={"content": "Hello"})
    assert response.status_code == 201
    assert response.json()["author"] == "anonymous"


def test_list_posts_endpoint_returns_created_posts():
    client.post("/posts", json={"content": "List me"})
    response = client.get("/posts")
    assert response.status_code == 200
    assert isinstance(response.json(), list)
    assert any(post["content"] == "List me" for post in response.json())


def test_upvote_endpoint_increments_upvotes():
    created = client.post("/posts", json={"content": "Upvote me"}).json()
    response = client.post(f"/posts/{created['id']}/upvote")
    assert response.status_code == 200
    assert response.json()["upvotes"] == 1


def test_upvote_endpoint_missing_post_returns_404():
    response = client.post("/posts/999999/upvote")
    assert response.status_code == 404


def test_downvote_endpoint_increments_downvotes():
    created = client.post("/posts", json={"content": "Downvote me"}).json()
    response = client.post(f"/posts/{created['id']}/downvote")
    assert response.status_code == 200
    assert response.json()["downvotes"] == 1


def test_downvote_endpoint_missing_post_returns_404():
    response = client.post("/posts/999999/downvote")
    assert response.status_code == 404
