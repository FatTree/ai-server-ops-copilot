"""In-memory simulator state.

Time-based behavior (BMC boot, firmware update, tests) is computed from the
clock, and settled lazily by `refresh()` at the start of every request.
All endpoints are `async def`, so state changes never interleave.
"""

from __future__ import annotations

import itertools
from dataclasses import dataclass, field
from enum import StrEnum

from .clock import Clock
from .fixtures import COMPONENTS, FIRMWARE_CATALOG, GPUS_PER_NODE, Level, Node, build_fleet

MISSING_GPU_INDEX = 2
DOWN_NVLINK_PORT = "GPU1_Link5"
NVLINK_PORTS_PER_GPU = 18


class FaultType(StrEnum):
    BMC_NO_IP = "bmc_no_ip"  # E1
    FIRMWARE_UPDATE_FAIL = "firmware_update_fail"  # E2
    GPU_MISSING = "gpu_missing"  # E3
    NVLINK_DOWN = "nvlink_down"  # E4
    LOG_INCOMPLETE = "log_incomplete"  # E5


class BmcState(StrEnum):
    OFF = "off"
    BOOTING = "booting"
    READY = "ready"
    NO_IP = "no_ip"


class RunStatus(StrEnum):
    RUNNING = "running"
    PASSED = "passed"
    FAILED = "failed"


class NotFound(Exception):
    pass


class BmcUnavailable(Exception):
    pass


class Conflict(Exception):
    pass


class BadRequest(Exception):
    pass


@dataclass
class SimConfig:
    bmc_boot_seconds: float = 20
    firmware_update_seconds: float = 30
    l10_test_seconds: float = 60
    l11_test_seconds: float = 120


@dataclass
class Event:
    id: int
    created: float
    severity: str  # OK | Warning | Critical
    message_id: str
    message: str


@dataclass
class UpdateTask:
    id: int
    node_id: str
    component: str
    from_version: str
    to_version: str
    started_at: float
    duration: float
    state: str = "Running"  # Running | Completed | Exception
    ended_at: float | None = None
    message: str = "Update in progress"


@dataclass
class TestItem:
    __test__ = False  # not a pytest test class

    name: str
    result: str = "pending"  # pending | pass | fail
    detail: str = ""


@dataclass
class TestRun:
    __test__ = False  # not a pytest test class

    node_id: str
    level: Level
    started_at: float
    duration: float
    items: list[TestItem]
    status: RunStatus = RunStatus.RUNNING
    ended_at: float | None = None
    failures: list[str] = field(default_factory=list)


TEST_ITEMS: dict[Level, list[str]] = {
    Level.L10: ["bmc_health", "gpu_inventory", "gpu_diag", "memory"],
    Level.L11: ["bmc_health", "gpu_inventory", "nvlink_topology", "rack_stress"],
}


class SimState:
    def __init__(self, clock: Clock, config: SimConfig | None = None) -> None:
        self.clock = clock
        self.config = config or SimConfig()
        self.reset()

    # ----- lifecycle -------------------------------------------------------

    def reset(self) -> None:
        self.nodes: dict[str, Node] = build_fleet()
        self.faults: dict[str, set[FaultType]] = {}
        self.events: dict[str, list[Event]] = {nid: [] for nid in self.nodes}
        self.tasks: dict[int, UpdateTask] = {}
        self.tests: dict[tuple[str, Level], TestRun] = {}
        self._task_ids = itertools.count(1)
        self._event_ids = itertools.count(1)

    def refresh(self) -> None:
        now = self.clock.now()
        for task in self.tasks.values():
            if task.state == "Running" and now >= task.started_at + task.duration:
                self._finish_update(task, task.started_at + task.duration)
        for run in self.tests.values():
            if run.status is RunStatus.RUNNING and now >= run.started_at + run.duration:
                self._finish_test(run, run.started_at + run.duration)

    # ----- lookup ----------------------------------------------------------

    def node(self, node_id: str) -> Node:
        try:
            return self.nodes[node_id]
        except KeyError:
            raise NotFound(f"node {node_id} not found") from None

    def rack_nodes(self, rack_id: str) -> list[Node]:
        nodes = [n for n in self.nodes.values() if n.rack_id == rack_id]
        if not nodes:
            raise NotFound(f"rack {rack_id} not found")
        return nodes

    def has_fault(self, node_id: str, fault: FaultType) -> bool:
        return fault in self.faults.get(node_id, set())

    # ----- power and BMC ---------------------------------------------------

    def power_on(self, node_id: str) -> Node:
        node = self.node(node_id)
        if node.powered_at is None:
            node.powered_at = self.clock.now()
            self._event(node_id, "OK", "Sim.PowerOn", "AC power applied, BMC booting")
        return node

    def power_off(self, node_id: str) -> Node:
        node = self.node(node_id)
        node.powered_at = None
        return node

    def bmc_state(self, node: Node) -> BmcState:
        if node.powered_at is None:
            return BmcState.OFF
        if self.clock.now() - node.powered_at < self.config.bmc_boot_seconds:
            return BmcState.BOOTING
        if self.has_fault(node.id, FaultType.BMC_NO_IP):
            return BmcState.NO_IP
        return BmcState.READY

    def require_bmc(self, node_id: str) -> Node:
        node = self.node(node_id)
        state = self.bmc_state(node)
        if state is not BmcState.READY:
            raise BmcUnavailable(f"BMC of {node_id} is not reachable ({state})")
        return node

    def leases(self) -> list[Node]:
        return [n for n in self.nodes.values() if self.bmc_state(n) is BmcState.READY]

    # ----- hardware view ---------------------------------------------------

    def gpu_indexes(self, node_id: str) -> list[int]:
        gpus = list(range(GPUS_PER_NODE))
        if self.has_fault(node_id, FaultType.GPU_MISSING):
            gpus.remove(MISSING_GPU_INDEX)
        return gpus

    def nvlink_ports(self, node_id: str) -> list[tuple[str, str]]:
        """(port id, LinkStatus) for every GPU NVLink port on the node."""
        ports = []
        for gpu in self.gpu_indexes(node_id):
            for link in range(NVLINK_PORTS_PER_GPU):
                port = f"GPU{gpu}_Link{link}"
                down = port == DOWN_NVLINK_PORT and self.has_fault(node_id, FaultType.NVLINK_DOWN)
                ports.append((port, "LinkDown" if down else "LinkUp"))
        return ports

    def health(self, node_id: str) -> str:
        if self.has_fault(node_id, FaultType.GPU_MISSING):
            return "Critical"
        if self.has_fault(node_id, FaultType.NVLINK_DOWN):
            return "Warning"
        return "OK"

    # ----- faults ----------------------------------------------------------

    def inject(self, node_id: str, fault: FaultType) -> None:
        self.node(node_id)
        self.faults.setdefault(node_id, set()).add(fault)
        if fault is FaultType.GPU_MISSING:
            self._event(
                node_id, "Critical", "Sim.GpuMissing", f"GPU_{MISSING_GPU_INDEX} not detected on PCIe bus"
            )
        elif fault is FaultType.NVLINK_DOWN:
            self._event(node_id, "Warning", "Sim.NvlinkDown", f"NVLink port {DOWN_NVLINK_PORT} link down")

    def clear(self, node_id: str, fault: FaultType | None = None) -> None:
        self.node(node_id)
        if fault is None:
            self.faults.pop(node_id, None)
        else:
            self.faults.get(node_id, set()).discard(fault)

    # ----- firmware --------------------------------------------------------

    def start_update(self, node_id: str, image_uri: str) -> UpdateTask:
        node = self.require_bmc(node_id)
        component, version = self._parse_image(image_uri)
        if any(t.node_id == node_id and t.state == "Running" for t in self.tasks.values()):
            raise Conflict(f"an update is already running on {node_id}")
        task = UpdateTask(
            id=next(self._task_ids),
            node_id=node_id,
            component=component,
            from_version=node.firmware[component],
            to_version=version,
            started_at=self.clock.now(),
            duration=self.config.firmware_update_seconds,
        )
        self.tasks[task.id] = task
        self._event(node_id, "OK", "Update.1.0.UpdateInProgress", f"{component} update to {version} started")
        return task

    def task(self, node_id: str, task_id: int) -> UpdateTask:
        task = self.tasks.get(task_id)
        if task is None or task.node_id != node_id:
            raise NotFound(f"task {task_id} not found on {node_id}")
        return task

    def _parse_image(self, image_uri: str) -> tuple[str, str]:
        prefix = "fw://"
        parts = image_uri.removeprefix(prefix).split("/") if image_uri.startswith(prefix) else []
        if len(parts) != 2:
            raise BadRequest("ImageURI must look like fw://<COMPONENT>/<VERSION>")
        component, version = parts
        if component not in COMPONENTS or version not in FIRMWARE_CATALOG[component]:
            raise BadRequest(f"unknown image {image_uri}")
        return component, version

    def _finish_update(self, task: UpdateTask, at: float) -> None:
        task.ended_at = at
        if self.has_fault(task.node_id, FaultType.FIRMWARE_UPDATE_FAIL):
            task.state = "Exception"
            task.message = "Image verification failed; component left on previous version"
            self._event(task.node_id, "Critical", "Update.1.0.VerificationFailed", task.message)
            return
        self.nodes[task.node_id].firmware[task.component] = task.to_version
        task.state = "Completed"
        task.message = f"{task.component} updated to {task.to_version}"
        self._event(task.node_id, "OK", "Update.1.0.UpdateSuccessful", task.message)

    # ----- tests -----------------------------------------------------------

    def start_test(self, node_id: str, level: Level) -> TestRun:
        node = self.require_bmc(node_id)
        if level is Level.L11 and node.rack_id is None:
            raise BadRequest(f"{node_id} is not in a rack; L11 needs a rack node")
        current = self.tests.get((node_id, level))
        if current and current.status is RunStatus.RUNNING:
            raise Conflict(f"{level} test already running on {node_id}")
        duration = self.config.l10_test_seconds if level is Level.L10 else self.config.l11_test_seconds
        run = TestRun(
            node_id=node_id,
            level=level,
            started_at=self.clock.now(),
            duration=duration,
            items=[TestItem(name) for name in TEST_ITEMS[level]],
        )
        self.tests[(node_id, level)] = run
        return run

    def stop_test(self, node_id: str, level: Level) -> TestRun:
        run = self.test(node_id, level)
        if run.status is RunStatus.RUNNING:
            run.status = RunStatus.FAILED
            run.ended_at = self.clock.now()
            run.failures = ["stopped by operator"]
        return run

    def test(self, node_id: str, level: Level) -> TestRun:
        self.node(node_id)
        run = self.tests.get((node_id, level))
        if run is None:
            raise NotFound(f"no {level} test has run on {node_id}")
        return run

    def _finish_test(self, run: TestRun, at: float) -> None:
        nid = run.node_id
        for item in run.items:
            item.result = "pass"
        if self.has_fault(nid, FaultType.GPU_MISSING):
            self._fail(run, "gpu_inventory", f"expected {GPUS_PER_NODE} GPUs, found {GPUS_PER_NODE - 1}")
        if run.level is Level.L11 and self.has_fault(nid, FaultType.NVLINK_DOWN):
            self._fail(run, "nvlink_topology", f"port {DOWN_NVLINK_PORT} is LinkDown")
        run.status = RunStatus.FAILED if run.failures else RunStatus.PASSED
        run.ended_at = at

    @staticmethod
    def _fail(run: TestRun, item_name: str, detail: str) -> None:
        for item in run.items:
            if item.name == item_name:
                item.result = "fail"
                item.detail = detail
        run.failures.append(f"{item_name}: {detail}")

    # ----- helpers ---------------------------------------------------------

    def _event(self, node_id: str, severity: str, message_id: str, message: str) -> None:
        self.events[node_id].append(
            Event(next(self._event_ids), self.clock.now(), severity, message_id, message)
        )
