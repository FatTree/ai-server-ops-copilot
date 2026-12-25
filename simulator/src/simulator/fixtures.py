"""Demo fleet. Everything here is invented (see AGENTS.md §5.1).

Fleet (spec-v2 §4):
- L10: 60 single compute nodes, ids L10-0001 .. L10-0060
- L11: 10 racks (R01 .. R10) x 18 compute nodes, ids R01-N01 .. R10-N18
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum

COMPONENTS = ("BMC", "BIOS", "GPU")

# Versions the simulator can install. The last entry is the newest.
FIRMWARE_CATALOG: dict[str, list[str]] = {
    "BMC": ["1.5.2", "1.6.0"],
    "BIOS": ["2.2.0", "2.3.1"],
    "GPU": ["95.02.B3", "96.00.A1"],
}

GPUS_PER_NODE = 4
NODES_PER_RACK = 18
L10_NODE_COUNT = 60
RACK_COUNT = 10

# Nodes that start on an older version, so the firmware demo has something to fix.
OUTDATED: dict[str, dict[str, str]] = {
    "L10-0005": {"BMC": "1.5.2"},
    "L10-0012": {"BIOS": "2.2.0"},
    "R03-N04": {"GPU": "95.02.B3"},
    "R03-N09": {"GPU": "95.02.B3"},
    "R03-N15": {"GPU": "95.02.B3"},
}


class Level(StrEnum):
    L10 = "L10"
    L11 = "L11"


@dataclass
class Node:
    id: str
    index: int
    serial: str
    mac: str
    model: str
    level: Level
    rack_id: str | None
    slot: int | None
    firmware: dict[str, str] = field(default_factory=dict)
    powered_at: float | None = None

    @property
    def ip(self) -> str:
        return f"10.20.{self.index // 250}.{self.index % 250 + 10}"


def latest(component: str) -> str:
    return FIRMWARE_CATALOG[component][-1]


def _mac(index: int) -> str:
    # 02:... is a locally administered address, never a real vendor MAC.
    return f"02:00:00:{(index >> 16) & 0xFF:02x}:{(index >> 8) & 0xFF:02x}:{index & 0xFF:02x}"


def build_fleet() -> dict[str, Node]:
    nodes: dict[str, Node] = {}
    index = 0

    def add(node_id: str, model: str, level: Level, rack: str | None, slot: int | None) -> None:
        nonlocal index
        index += 1
        fw = {c: latest(c) for c in COMPONENTS}
        fw.update(OUTDATED.get(node_id, {}))
        nodes[node_id] = Node(
            id=node_id,
            index=index,
            serial=f"SN-DEMO-{index:04d}",
            mac=_mac(index),
            model=model,
            level=level,
            rack_id=rack,
            slot=slot,
            firmware=fw,
        )

    for i in range(1, L10_NODE_COUNT + 1):
        add(f"L10-{i:04d}", "GB200" if i <= 40 else "GB300", Level.L10, None, None)

    for r in range(1, RACK_COUNT + 1):
        rack = f"R{r:02d}"
        model = "GB200" if r <= 6 else "GB300"
        for n in range(1, NODES_PER_RACK + 1):
            add(f"{rack}-N{n:02d}", model, Level.L11, rack, n)

    return nodes
