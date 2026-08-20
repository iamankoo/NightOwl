"""File storage abstraction.

The resume library needs to save uploaded files somewhere and later read or
delete them by a stored path. Routing all of that through this interface
means the backing implementation can move from local disk to object storage
(S3-compatible, etc.) later without touching services or API routes.
"""
import uuid
from abc import ABC, abstractmethod
from pathlib import Path


class StorageBackend(ABC):
    @abstractmethod
    def save(self, content: bytes, filename: str) -> str:
        """Persist `content` and return a backend-relative path to it."""

    @abstractmethod
    def read(self, path: str) -> bytes:
        """Read back the content stored at `path`."""

    @abstractmethod
    def delete(self, path: str) -> None:
        """Delete the content stored at `path`, if it exists."""

    @abstractmethod
    def exists(self, path: str) -> bool:
        """Whether `path` currently refers to stored content."""


class LocalStorageBackend(StorageBackend):
    """Stores files on the local filesystem under a configured root
    directory, keeping only backend-relative paths in the database.
    """

    def __init__(self, root_dir: str):
        self.root = Path(root_dir).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def _resolve(self, path: str) -> Path:
        resolved = (self.root / path).resolve()
        if self.root not in resolved.parents and resolved != self.root:
            raise ValueError(f"Path {path!r} escapes storage root")
        return resolved

    def save(self, content: bytes, filename: str) -> str:
        suffix = Path(filename).suffix.lower()
        stored_name = f"{uuid.uuid4()}{suffix}"
        destination = self.root / stored_name
        destination.write_bytes(content)
        return stored_name

    def read(self, path: str) -> bytes:
        return self._resolve(path).read_bytes()

    def delete(self, path: str) -> None:
        target = self._resolve(path)
        if target.exists():
            target.unlink()

    def exists(self, path: str) -> bool:
        return self._resolve(path).exists()
