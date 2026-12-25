"""Database models (spec-v2 §4).

Timestamps are stored as naive UTC so SQLite (tests) and PostgreSQL behave the same.
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from enum import StrEnum

from sqlalchemy import Date, DateTime, Enum, ForeignKey, Integer, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def utcnow() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


class Level(StrEnum):
    L10 = "L10"
    L11 = "L11"


class Stage(StrEnum):
    """Stages in order (spec-v2 §3.2 / §3.3)."""

    CHECKIN = "checkin"
    BMC = "bmc"
    FIRMWARE = "firmware"
    TEST = "test"
    LOGS = "logs"
    DONE = "done"


STAGE_ORDER: list[Stage] = list(Stage)


class StageStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    PASSED = "passed"
    FAILED = "failed"


def _enum(e: type[StrEnum]) -> Enum:
    return Enum(e, native_enum=False, length=16, values_callable=lambda x: [m.value for m in x])


class Base(DeclarativeBase):
    pass


class Project(Base):
    __tablename__ = "projects"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    name: Mapped[str] = mapped_column(String(64))
    platform: Mapped[str] = mapped_column(String(32))
    start_date: Mapped[date] = mapped_column(Date)

    work_orders: Mapped[list[WorkOrder]] = relationship(back_populates="project")


class WorkOrder(Base):
    __tablename__ = "work_orders"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"))
    level: Mapped[Level] = mapped_column(_enum(Level))
    quantity: Mapped[int] = mapped_column(Integer)
    due_date: Mapped[date] = mapped_column(Date)

    project: Mapped[Project] = relationship(back_populates="work_orders")


class Rack(Base):
    __tablename__ = "racks"

    id: Mapped[str] = mapped_column(String(16), primary_key=True)
    work_order_id: Mapped[str] = mapped_column(ForeignKey("work_orders.id"), index=True)
    checked_in_at: Mapped[datetime | None] = mapped_column(DateTime)
    current_stage: Mapped[Stage] = mapped_column(_enum(Stage), default=Stage.CHECKIN)
    stage_status: Mapped[StageStatus] = mapped_column(_enum(StageStatus), default=StageStatus.PENDING)

    nodes: Mapped[list[Node]] = relationship(back_populates="rack", order_by="Node.slot")


class Node(Base):
    """One compute node. `id` is also the simulator's BMC id."""

    __tablename__ = "nodes"

    id: Mapped[str] = mapped_column(String(16), primary_key=True)
    serial: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    mac: Mapped[str] = mapped_column(String(17))
    model: Mapped[str] = mapped_column(String(16))
    level: Mapped[Level] = mapped_column(_enum(Level))
    work_order_id: Mapped[str | None] = mapped_column(ForeignKey("work_orders.id"), index=True)
    rack_id: Mapped[str | None] = mapped_column(ForeignKey("racks.id"), index=True)
    slot: Mapped[int | None] = mapped_column(Integer)
    checked_in_at: Mapped[datetime | None] = mapped_column(DateTime)
    current_stage: Mapped[Stage] = mapped_column(_enum(Stage), default=Stage.CHECKIN)
    stage_status: Mapped[StageStatus] = mapped_column(_enum(StageStatus), default=StageStatus.PENDING)
    bmc_ip: Mapped[str | None] = mapped_column(String(15))
    bmc_seen_at: Mapped[datetime | None] = mapped_column(DateTime)

    rack: Mapped[Rack | None] = relationship(back_populates="nodes")


class StageRun(Base):
    """History of every stage attempt, for nodes (L10 and L11 members)."""

    __tablename__ = "stage_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    level: Mapped[Level] = mapped_column(_enum(Level))
    node_id: Mapped[str] = mapped_column(ForeignKey("nodes.id"), index=True)
    rack_id: Mapped[str | None] = mapped_column(String(16), index=True)
    stage: Mapped[Stage] = mapped_column(_enum(Stage))
    status: Mapped[StageStatus] = mapped_column(_enum(StageStatus))
    started_at: Mapped[datetime] = mapped_column(DateTime)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime)
    detail: Mapped[str] = mapped_column(Text, default="")


class Setting(Base):
    __tablename__ = "settings"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[str] = mapped_column(String(256))
