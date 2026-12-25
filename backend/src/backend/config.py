from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    database_url: str = "sqlite+aiosqlite:///./dev.db"
    simulator_url: str = "http://127.0.0.1:8001"
    detector_enabled: bool = True
    detector_interval_seconds: float = 10.0
    probe_concurrency: int = 50

    @classmethod
    def from_env(cls) -> Settings:
        return cls(
            database_url=os.getenv("DATABASE_URL", cls.database_url),
            simulator_url=os.getenv("SIMULATOR_URL", cls.simulator_url),
            detector_enabled=os.getenv("DETECTOR_ENABLED", "1") != "0",
            detector_interval_seconds=float(os.getenv("DETECTOR_INTERVAL_SECONDS", "10")),
            probe_concurrency=int(os.getenv("PROBE_CONCURRENCY", "50")),
        )


# Defaults for the `settings` table (spec-v2 §9). Managers can change them via the API.
DEFAULT_SETTINGS: dict[str, str] = {
    "bmc_detect_timeout_sec": "300",
}
