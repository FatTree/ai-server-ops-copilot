from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field

from .models import Level, Stage, StageStatus


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class ProjectOut(ORM):
    id: str
    name: str
    platform: str
    start_date: date


class WorkOrderOut(ORM):
    id: str
    project_id: str
    level: Level
    quantity: int
    due_date: date
    checked_in: int = 0


class NodeOut(ORM):
    id: str
    serial: str
    model: str
    level: Level
    work_order_id: str | None
    rack_id: str | None
    slot: int | None
    checked_in_at: datetime | None
    current_stage: Stage
    stage_status: StageStatus
    bmc_ip: str | None


class StageRunOut(ORM):
    id: int
    stage: Stage
    status: StageStatus
    started_at: datetime
    ended_at: datetime | None
    detail: str


class NodeDetailOut(NodeOut):
    history: list[StageRunOut]


class StatusCounts(BaseModel):
    pending: int = 0
    running: int = 0
    passed: int = 0
    failed: int = 0


class RackOut(ORM):
    id: str
    work_order_id: str
    checked_in_at: datetime | None
    current_stage: Stage
    stage_status: StageStatus
    node_count: int
    nodes_at_stage: StatusCounts = Field(description="Node statuses at the rack's current stage")


class RackDetailOut(RackOut):
    nodes: list[NodeOut]


class CheckInIn(BaseModel):
    level: Level
    work_order_id: str = Field(examples=["L10-WO-0101"])
    serial_or_rack_id: str = Field(examples=["SN-DEMO-0001", "R03"])


class CheckInOut(BaseModel):
    level: Level
    work_order_id: str
    node_ids: list[str]
    remaining: int = Field(description="Units in the work order not checked in yet")


class SettingOut(ORM):
    key: str
    value: str


class SettingIn(BaseModel):
    value: float


class DetectionOut(BaseModel):
    skipped: bool
    passed: list[str]
    failed: list[str]
    waiting: list[str]
