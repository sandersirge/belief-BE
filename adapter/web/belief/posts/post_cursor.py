"""Opaque page cursors for `GET /posts`.

A cursor names the last post of a page by its id; the next page holds the posts
with lower ids. Clients treat it as an opaque string: they read it from the
`X-Next-Cursor` response header and send it back as the `cursor` query
parameter. It is URL-safe base64 of `id:<id>`, so the format can change without
breaking the API as long as old cursors stay readable.

AI assistance: written by Sander Sirge with Claude Code (Claude Opus 5.5, Dec
2026). See README.md#ai-usage.
"""

import base64
import binascii

_PREFIX = "id:"


class InvalidCursorError(ValueError):
    """The `cursor` query parameter is not one this API issued."""


def encode_cursor(post_id: int) -> str:
    """Encode a page position as an opaque, URL-safe string.

    Args:
        post_id: The id of the page's last post.

    Returns:
        str: URL-safe base64 without padding.
    """
    raw = f"{_PREFIX}{post_id}".encode()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def decode_cursor(value: str) -> int:
    """Decode a string made by `encode_cursor`.

    Args:
        value: The `cursor` query parameter.

    Returns:
        int: The id of the previous page's last post.

    Raises:
        InvalidCursorError: The value is not a cursor this API issued.
    """
    try:
        raw = base64.urlsafe_b64decode(value + "=" * (-len(value) % 4)).decode()
    except (binascii.Error, UnicodeDecodeError, ValueError) as error:
        raise InvalidCursorError(value) from error
    id_text = raw.removeprefix(_PREFIX)
    if id_text == raw or not id_text.isascii() or not id_text.isdigit():
        raise InvalidCursorError(value)
    post_id = int(id_text)
    if post_id < 1:
        raise InvalidCursorError(value)
    return post_id
