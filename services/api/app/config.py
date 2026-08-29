from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

DEFAULT_KALSHI_HOST = "https://external-api.demo.kalshi.co/trade-api/v2"

FORBIDDEN_HOSTS = (
    "https://external-api.kalshi.com",
    "https://api.elections.kalshi.com",
)


@dataclass(frozen=True)
class Settings:
    kalshi_host: str
    kalshi_api_key_id: str | None
    kalshi_private_key_path: Path | None

    @property
    def live_enabled(self) -> bool:
        if not self.kalshi_api_key_id:
            return False
        if self.kalshi_private_key_path is None:
            return False
        if not self.kalshi_private_key_path.is_file():
            return False
        if self.kalshi_private_key_path.stat().st_size == 0:
            return False
        return True

    @property
    def fixture_mode(self) -> bool:
        return not self.live_enabled


def load_settings(environ: dict[str, str] | None = None) -> Settings:
    env = environ if environ is not None else os.environ
    host = env.get("KALSHI_HOST", DEFAULT_KALSHI_HOST).rstrip("/")
    if any(host.startswith(forbidden) for forbidden in FORBIDDEN_HOSTS):
        raise ValueError("KALSHI_HOST must not point at production Kalshi endpoints")
    key_path_raw = env.get("KALSHI_PRIVATE_KEY_PATH", "").strip()
    key_path = Path(key_path_raw) if key_path_raw else None
    return Settings(
        kalshi_host=host,
        kalshi_api_key_id=env.get("KALSHI_API_KEY_ID") or None,
        kalshi_private_key_path=key_path,
    )


def load_env_file(path: Path) -> None:
    if not path.is_file():
        return
    for line in path.read_text().splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, value = stripped.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip())
