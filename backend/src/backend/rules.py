"""Rule engine: deterministic Pass / Fail decisions (AGENTS.md §5.3).

Pure functions only, so they are trivial to test. The LLM never decides these.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime

from .models import STAGE_ORDER, Stage, StageStatus


def bmc_result(*, reachable: bool, checked_in_at: datetime, now: datetime, timeout_sec: float) -> StageStatus:
    """BMC stage: pass when Redfish answers; fail after the timeout; otherwise keep waiting.

    A node that failed can still pass later (operator re-seated the cable).
    """
    if reachable:
        return StageStatus.PASSED
    if (now - checked_in_at).total_seconds() >= timeout_sec:
        return StageStatus.FAILED
    return StageStatus.RUNNING


def next_stage(stage: Stage) -> Stage:
    i = STAGE_ORDER.index(stage)
    return STAGE_ORDER[min(i + 1, len(STAGE_ORDER) - 1)]


def rack_rollup(nodes: Iterable[tuple[Stage, StageStatus]]) -> tuple[Stage, StageStatus]:
    """Rack state from its nodes: the rack sits at its slowest node's stage.

    At that stage: any failed -> failed; any running -> running; else pending.
    All nodes done -> done / passed.
    """
    items = list(nodes)
    if not items:
        return Stage.CHECKIN, StageStatus.PENDING
    slowest = min(STAGE_ORDER.index(s) for s, _ in items)
    stage = STAGE_ORDER[slowest]
    if stage is Stage.DONE:
        return Stage.DONE, StageStatus.PASSED
    at_stage = {st for s, st in items if s is stage}
    for status in (StageStatus.FAILED, StageStatus.RUNNING):
        if status in at_stage:
            return stage, status
    return stage, StageStatus.PENDING
