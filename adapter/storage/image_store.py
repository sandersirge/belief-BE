"""Where uploaded post images are kept.

Images live in a directory, `UPLOAD_DIR`, which on Kubernetes is the Longhorn
volume `belief-be-uploads-shared`. They are stored under object keys such as
`posts/<uuid>.png`, which the database keeps as the post's `image_path`. The web
adapter decides who may see an image; the store only saves and loads bytes. The
`ImageStore` protocol keeps the controller independent of the storage, so an
object store could replace the directory later.

AI assistance: written by Sander Sirge with Claude Code (Anthropic, Nov 2026),
then reviewed and tested by the developer. See README.md#ai-usage.
"""

from pathlib import Path
from typing import Protocol


def is_safe_key(key: str) -> bool:
    """Return whether `key` stays inside the uploads area.

    The image route receives keys from the URL, so path traversal and absolute
    paths are refused before any lookup.

    Args:
        key: An object key such as `posts/abc.png`.

    Returns:
        bool: True if the key has no empty, `.` or `..` segments and no backslash.
    """
    if not key or "\\" in key or key.startswith("/"):
        return False
    return all(part not in ("", ".", "..") for part in key.split("/"))


class ImageStore(Protocol):
    """Saves and loads uploaded images by object key."""

    def save(self, key: str, data: bytes) -> None:
        """Store `data` under `key`."""
        ...

    def load(self, key: str) -> bytes | None:
        """Return the bytes stored under `key`, or None if there are none."""
        ...


class FileImageStore:
    """Keeps images in a directory, a Longhorn volume on Kubernetes."""

    def __init__(self, root: str) -> None:
        """Use `root` as the uploads directory.

        Args:
            root: Directory that object keys are resolved against.
        """
        self._root = Path(root)

    def save(self, key: str, data: bytes) -> None:
        """Write `data` to `<root>/<key>`, creating folders as needed.

        Args:
            key: The object key.
            data: The image bytes.

        Raises:
            ValueError: If the key would leave `root`.
        """
        path = self._path(key)
        if path is None:
            raise ValueError(f"Unsafe image key: {key!r}")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)

    def load(self, key: str) -> bytes | None:
        """Read `<root>/<key>`, refusing anything outside `root`.

        Args:
            key: The object key.

        Returns:
            bytes | None: The file's bytes, or None if it is missing or outside `root`.
        """
        path = self._path(key)
        if path is None or not path.is_file():
            return None
        return path.read_bytes()

    def _path(self, key: str) -> Path | None:
        if not is_safe_key(key):
            return None
        root = self._root.resolve()
        path = (root / key).resolve()
        return path if root in path.parents else None
