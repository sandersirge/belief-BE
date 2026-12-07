"""Tests for the opaque `GET /posts` page cursor.

AI assistance: written by Sander Sirge with Claude Code (Claude Opus 5.5, Dec
2026). See README.md#ai-usage.
"""

import base64

import pytest

from adapter.web.belief.posts.post_cursor import (
    InvalidCursorError,
    decode_cursor,
    encode_cursor,
)


@pytest.mark.parametrize("post_id", [1, 42, 2_147_483_647])
def test_a_cursor_round_trips(post_id: int):
    encoded = encode_cursor(post_id)

    assert decode_cursor(encoded) == post_id
    assert encoded.isascii()
    assert not set(encoded) & set("+/=")


def _b64(text: str) -> str:
    return base64.urlsafe_b64encode(text.encode()).decode().rstrip("=")


@pytest.mark.parametrize(
    "value",
    [
        "",
        "not base64 !",
        _b64("42"),
        _b64("id:"),
        _b64("id:abc"),
        _b64("id:-3"),
        _b64("id:0"),
        _b64("id:٤٢"),
        _b64("2026-12-07T12:00:00+00:00|42"),
        base64.urlsafe_b64encode(b"\xff\xfe").decode(),
    ],
)
def test_a_cursor_this_api_did_not_issue_is_rejected(value: str):
    with pytest.raises(InvalidCursorError):
        decode_cursor(value)
