from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

app = FastAPI(title="BELIEF Backend")
posts: list[dict] = []
next_id: int = 1

class PostCreate(BaseModel):
    """Data required to create a new post."""
    content: str
    author: str | None = None



@app.get("/health")
def health() -> dict[str, str]:
    """Basic health check endpoint used to confirm the app is running."""
    return {"status": "ok"}


@app.post("/posts", status_code=201)
def create_post(post: PostCreate) -> dict:
    """Create a new post. Defaults the author to 'anonymous' if not given."""
    global next_id

    author = (post.author or "").strip() or "anonymous"
    new_post = {
        "id": next_id,
        "content": post.content,
        "author": author,
        "upvotes": 0,
        "downvotes": 0,
    }
    posts.append(new_post)
    next_id += 1
    return new_post


@app.get("/posts")
def list_posts() -> list[dict]:
    """Return all posts, newest first."""
    return list(reversed(posts))


def _find_post(post_id: int) -> dict:
    for post in posts:
        if post["id"] == post_id:
            return post
    raise HTTPException(status_code=404, detail="Post not found")


@app.post("/posts/{post_id}/upvote")
def upvote_post(post_id: int) -> dict:
    """Increment the upvote count for a post."""
    post = _find_post(post_id)
    post["upvotes"] += 1
    return post


@app.post("/posts/{post_id}/downvote")
def downvote_post(post_id: int) -> dict:
    """Increment the downvote count for a post."""
    post = _find_post(post_id)
    post["downvotes"] += 1
    return post