from __future__ import annotations

from datetime import datetime, timedelta

from backend.models import Stage, StageStatus
from backend.rules import bmc_result, next_stage, rack_rollup

T0 = datetime(2027, 1, 1, 8, 0, 0)


def test_bmc_result_passes_when_reachable_even_after_timeout():
    assert bmc_result(reachable=True, checked_in_at=T0, now=T0 + timedelta(hours=1), timeout_sec=300) is (
        StageStatus.PASSED
    )


def test_bmc_result_waits_before_timeout():
    now = T0 + timedelta(seconds=299)
    assert bmc_result(reachable=False, checked_in_at=T0, now=now, timeout_sec=300) is StageStatus.RUNNING


def test_bmc_result_fails_at_timeout():
    now = T0 + timedelta(seconds=300)
    assert bmc_result(reachable=False, checked_in_at=T0, now=now, timeout_sec=300) is StageStatus.FAILED


def test_next_stage_follows_order_and_stops_at_done():
    assert next_stage(Stage.CHECKIN) is Stage.BMC
    assert next_stage(Stage.BMC) is Stage.FIRMWARE
    assert next_stage(Stage.DONE) is Stage.DONE


def test_rack_rollup_sits_at_slowest_node():
    nodes = [(Stage.FIRMWARE, StageStatus.PENDING)] * 17 + [(Stage.BMC, StageStatus.RUNNING)]
    assert rack_rollup(nodes) == (Stage.BMC, StageStatus.RUNNING)


def test_rack_rollup_failed_wins_at_stage():
    nodes = [
        (Stage.BMC, StageStatus.RUNNING),
        (Stage.BMC, StageStatus.FAILED),
        (Stage.FIRMWARE, StageStatus.PENDING),
    ]
    assert rack_rollup(nodes) == (Stage.BMC, StageStatus.FAILED)


def test_rack_rollup_all_moved_on_is_pending_next_stage():
    assert rack_rollup([(Stage.FIRMWARE, StageStatus.PENDING)] * 18) == (Stage.FIRMWARE, StageStatus.PENDING)


def test_rack_rollup_all_done():
    assert rack_rollup([(Stage.DONE, StageStatus.PASSED)] * 18) == (Stage.DONE, StageStatus.PASSED)
