from __future__ import annotations

import hashlib
import json
from contextlib import suppress
from pathlib import Path

from platformdirs import user_config_dir, user_data_dir

_CONFIG_FILE = Path(user_config_dir("charlie", appauthor=False)) / "config.json"
_REPO_CLONE_PATH = Path(user_data_dir("charlie", appauthor=False)) / "repo"

_root_override: Path | None = None


def override_root(path: Path | None) -> None:
    global _root_override
    _root_override = find_content_root(path.resolve()) if path else None


def find_content_root(path: Path) -> Path:
    # Indexing only a subfolder would hide dependents elsewhere in the repo, so climb to the top of it.
    for candidate in (path, *path.parents):
        if (candidate / "Packs").is_dir() or (candidate / ".git").exists():
            return candidate
    return path


class Config:
    def __init__(self) -> None:
        self._path = _CONFIG_FILE
        # A sandboxed agent may have read-only access here, which is enough to answer questions.
        with suppress(OSError):
            self._path.parent.mkdir(parents=True, exist_ok=True)
            _REPO_CLONE_PATH.parent.mkdir(parents=True, exist_ok=True)

    @property
    def path(self) -> Path:
        return self._path

    @property
    def is_configured(self) -> bool:
        return self.repo_local_path.exists()

    @property
    def managed_path(self) -> Path:
        return _REPO_CLONE_PATH

    @property
    def repo_local_path(self) -> Path:
        return _root_override or self._configured_root()

    def _configured_root(self) -> Path:
        local = self.load().get("local_path")
        if self.load().get("content_source") == "local" and local:
            return Path(local)
        return _REPO_CLONE_PATH

    @property
    def db_path(self) -> Path:
        if _root_override is None or _root_override == self._configured_root():
            return _REPO_CLONE_PATH.parent / "index.db"
        digest = hashlib.blake2b(str(_root_override).encode("utf-8", "surrogateescape"), digest_size=6).hexdigest()
        return self.root_indexes_dir / f"{_root_override.name}-{digest}.db"

    @property
    def root_indexes_dir(self) -> Path:
        return _REPO_CLONE_PATH.parent / "indexes"

    def load(self) -> dict:
        if not self._path.exists():
            return {}
        try:
            return json.loads(self._path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return {}

    def save(self, data: dict) -> None:
        self._path.write_text(json.dumps(data, indent=2), encoding="utf-8")

    def get_repo_url(self) -> str | None:
        return self.load().get("repo_url")

    def set_repo_url(self, url: str) -> None:
        data = self.load()
        data["repo_url"] = url
        self.save(data)

    def get_content_source(self) -> str:
        # Content under --root belongs to the user and must never be re-downloaded over.
        if _root_override is not None:
            return "local"
        return self.load().get("content_source", "git")

    def set_content_source(self, source: str) -> None:
        data = self.load()
        data["content_source"] = source
        self.save(data)

    def get_insecure(self) -> bool:
        return bool(self.load().get("xsoar_insecure", False))

    def set_insecure(self, insecure: bool) -> None:
        data = self.load()
        data["xsoar_insecure"] = insecure
        self.save(data)

    def get_downloaded_at(self) -> float | None:
        return self.load().get("xsoar_downloaded_at")

    def set_downloaded_at(self, timestamp: float) -> None:
        data = self.load()
        data["xsoar_downloaded_at"] = timestamp
        self.save(data)

    def set_local_path(self, path: Path) -> None:
        data = self.load()
        data["content_source"] = "local"
        data["local_path"] = str(path)
        self.save(data)
