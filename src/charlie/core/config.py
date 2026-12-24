from __future__ import annotations

import hashlib
import json
from contextlib import suppress
from pathlib import Path

from platformdirs import user_config_dir, user_data_dir

_CONFIG_FILE = Path(user_config_dir("charlie", appauthor=False)) / "config.json"
_REPO_CLONE_PATH = Path(user_data_dir("charlie", appauthor=False)) / "repo"

# Its settings sit at the top level of the config file, where they were before environments had names.
DEFAULT_ENVIRONMENT = "default"

_root_override: Path | None = None
_environment_override: str | None = None


def override_root(path: Path | None) -> None:
    global _root_override
    _root_override = find_content_root(path.resolve()) if path else None


def override_environment(name: str | None) -> None:
    global _environment_override
    _environment_override = name


def chosen_environment() -> str | None:
    """The environment given with --env or CHARLIE_ENV, if any."""
    return _environment_override


def find_content_root(path: Path) -> Path:
    # Indexing only a subfolder would hide dependents elsewhere in the repo, so climb to the top of it.
    for candidate in (path, *path.parents):
        if (candidate / "Packs").is_dir() or (candidate / ".git").exists():
            return candidate
    return path


class Config:
    _environment: str | None = None

    def __init__(self, environment: str | None = None) -> None:
        self._path = _CONFIG_FILE
        self._environment = environment
        # A sandboxed agent may have read-only access here, which is enough to answer questions.
        with suppress(OSError):
            self._path.parent.mkdir(parents=True, exist_ok=True)
            _REPO_CLONE_PATH.parent.mkdir(parents=True, exist_ok=True)

    @property
    def path(self) -> Path:
        return self._path

    @property
    def environment(self) -> str:
        return self._environment or _environment_override or self.current_environment

    @property
    def current_environment(self) -> str:
        current = self.load().get("current_environment")
        return current if current in self._named_environments() else DEFAULT_ENVIRONMENT

    @property
    def environments(self) -> list[str]:
        named = sorted(self._named_environments(), key=str.casefold)
        return [DEFAULT_ENVIRONMENT, *named] if self._has_default() else named

    def _named_environments(self) -> dict[str, dict]:
        return self.load().get("environments", {})

    def _has_default(self) -> bool:
        return "content_source" in self.load() or (_REPO_CLONE_PATH.parent / "index.db").exists()

    def use_environment(self, name: str) -> None:
        data = self.load()
        data["current_environment"] = name
        self.save(data)

    def forget_environment(self) -> None:
        data = self.load()
        data.get("environments", {}).pop(self.environment, None)
        if data.get("current_environment") == self.environment:
            del data["current_environment"]
        self.save(data)

    @property
    def is_configured(self) -> bool:
        return self.repo_local_path.exists()

    @property
    def storage_dir(self) -> Path:
        """Where Charlie keeps this environment's clone and index."""
        data_dir = _REPO_CLONE_PATH.parent
        return data_dir if self.environment == DEFAULT_ENVIRONMENT else data_dir / "environments" / self.environment

    @property
    def managed_path(self) -> Path:
        return self.storage_dir / _REPO_CLONE_PATH.name

    @property
    def _root(self) -> Path | None:
        return None if self._environment else _root_override

    @property
    def repo_local_path(self) -> Path:
        return self._root or self._configured_root()

    def _configured_root(self) -> Path:
        local = self.settings().get("local_path")
        if self.settings().get("content_source") == "local" and local:
            return Path(local)
        return self.managed_path

    @property
    def db_path(self) -> Path:
        root = self._root
        if root is None or root == self._configured_root():
            return self.storage_dir / "index.db"
        digest = hashlib.blake2b(str(root).encode("utf-8", "surrogateescape"), digest_size=6).hexdigest()
        return self.root_indexes_dir / f"{root.name}-{digest}.db"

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

    def settings(self) -> dict:
        """The part of the config that belongs to this environment."""
        if self.environment == DEFAULT_ENVIRONMENT:
            return self.load()
        return self._named_environments().get(self.environment, {})

    def update_settings(self, **values: object) -> None:
        data = self.load()
        if self.environment == DEFAULT_ENVIRONMENT:
            data.update(values)
        else:
            data.setdefault("environments", {}).setdefault(self.environment, {}).update(values)
        self.save(data)

    def get_repo_url(self) -> str | None:
        return self.settings().get("repo_url")

    def set_repo_url(self, url: str) -> None:
        self.update_settings(repo_url=url)

    def get_branch(self) -> str | None:
        return self.settings().get("branch")

    def get_content_source(self) -> str:
        # Content under --root belongs to the user and must never be re-downloaded over.
        if self._root is not None:
            return "local"
        return self.settings().get("content_source", "git")

    def set_content_source(self, source: str) -> None:
        self.update_settings(content_source=source)

    def get_insecure(self) -> bool:
        return bool(self.settings().get("xsoar_insecure", False))

    def set_insecure(self, insecure: bool) -> None:
        self.update_settings(xsoar_insecure=insecure)

    def get_downloaded_at(self) -> float | None:
        return self.settings().get("xsoar_downloaded_at")

    def set_downloaded_at(self, timestamp: float) -> None:
        self.update_settings(xsoar_downloaded_at=timestamp)

    def set_local_path(self, path: Path) -> None:
        self.update_settings(content_source="local", local_path=str(path))
