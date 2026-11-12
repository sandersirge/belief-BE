"""Tests for the local image store.

AI assistance: written by Sander Sirge with Claude Code (Anthropic, Nov 2026),
then reviewed and tested by the developer. See README.md#ai-usage.
"""

from pathlib import Path

import pytest

from adapter.storage.image_store import FileImageStore, is_safe_key


@pytest.mark.parametrize(
    ("key", "safe"),
    [
        ("posts/abc.png", True),
        ("posts/nested/abc.png", True),
        ("", False),
        ("/etc/passwd", False),
        ("posts/../secret.png", False),
        ("posts//abc.png", False),
        ("posts/./abc.png", False),
        ("posts\\abc.png", False),
    ],
)
def test_is_safe_key(key: str, safe: bool) -> None:
    assert is_safe_key(key) is safe


def test_file_store_saves_and_loads(tmp_path: Path) -> None:
    store = FileImageStore(str(tmp_path))

    store.save("posts/a.png", b"png-bytes")

    assert (tmp_path / "posts" / "a.png").read_bytes() == b"png-bytes"
    assert store.load("posts/a.png") == b"png-bytes"


def test_file_store_returns_none_for_missing_or_unsafe_keys(tmp_path: Path) -> None:
    (tmp_path.parent / "outside.png").write_bytes(b"secret")
    store = FileImageStore(str(tmp_path))

    assert store.load("posts/missing.png") is None
    assert store.load("../outside.png") is None


def test_file_store_refuses_to_save_an_unsafe_key(tmp_path: Path) -> None:
    store = FileImageStore(str(tmp_path))

    with pytest.raises(ValueError, match="Unsafe image key"):
        store.save("../escape.png", b"x")
