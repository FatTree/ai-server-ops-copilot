from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from ..config import DEFAULT_SETTINGS
from ..errors import BadRequest, NotFound
from ..models import Setting

# Validation per key: (min, max)
LIMITS: dict[str, tuple[float, float]] = {
    "bmc_detect_timeout_sec": (10, 3600),
}


async def get_float(session: AsyncSession, key: str) -> float:
    row = await session.get(Setting, key)
    return float(row.value if row else DEFAULT_SETTINGS[key])


async def set_value(session: AsyncSession, key: str, value: float) -> Setting:
    if key not in DEFAULT_SETTINGS:
        raise NotFound(f"unknown setting {key}")
    lo, hi = LIMITS[key]
    if not lo <= value <= hi:
        raise BadRequest(f"{key} must be between {lo:g} and {hi:g}")
    row = await session.get(Setting, key)
    if row is None:
        row = Setting(key=key, value=str(value))
        session.add(row)
    row.value = f"{value:g}"
    await session.commit()
    return row
