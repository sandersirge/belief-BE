"""WebSocket endpoint for authenticated and public post-feed updates.

AI assistance: developed by Ralf Andreas Vendel with GitHub Copilot (auto mode,
GPT-6) assisting, then reviewed and tested by the team. See README.md#ai-usage.
"""

import asyncio

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from adapter.web.belief.auth.auth_dependencies import (
    SESSION_COOKIE,
    AuthRepositoryDep,
    ResolveSessionUsecaseDep,
)
from adapter.web.belief.posts.posts_realtime import post_events, wait_for_disconnect
from application.config import get_cors_origins
from core.belief.auth.resolve_session_usecase import ResolveSessionUsecase

router = APIRouter()


@router.websocket("/ws/posts")
async def posts_websocket(
    websocket: WebSocket,
    auth_repository: AuthRepositoryDep,
    usecase: ResolveSessionUsecaseDep,
) -> None:
    """Stream post updates, filtering private content for each session."""
    origin = websocket.headers.get("origin")
    if origin is not None and origin not in get_cors_origins():
        await websocket.close(code=1008)
        return

    user_id: int | None = None
    session_hash: str | None = None
    result = await asyncio.to_thread(
        usecase.execute,
        ResolveSessionUsecase.RequestDto(token=websocket.cookies.get(SESSION_COOKIE)),
    )
    if result is not None:
        user_id = result.account.id
        session_hash = result.session_hash

    await post_events.connect(websocket, user_id, session_hash, auth_repository)
    try:
        await wait_for_disconnect(websocket)
    except WebSocketDisconnect:
        post_events.disconnect(websocket)
