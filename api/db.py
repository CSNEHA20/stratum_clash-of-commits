"""SQLAlchemy 2.0 persistence layer supporting PostgreSQL (production) and SQLite (local/CI)."""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import DateTime, Float, Integer, String, Text, create_engine, select
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker


class Base(DeclarativeBase):
    pass


class SnapshotRecord(Base):
    __tablename__ = "stratum_snapshots"

    snapshot_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    dataset_status: Mapped[str] = mapped_column(String(32), nullable=False)
    method_version: Mapped[str] = mapped_column(String(64), nullable=False)
    bundle_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    summary_json: Mapped[str] = mapped_column(Text, nullable=False)
    ingested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class ReportRecord(Base):
    __tablename__ = "stratum_reports"

    report_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    target_id: Mapped[str] = mapped_column(String(256), index=True, nullable=False)
    snapshot_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    canonical_sha256: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    payload_json: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class SimulationRunRecord(Base):
    __tablename__ = "stratum_simulation_runs"

    run_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    package_id: Mapped[str] = mapped_column(String(256), index=True, nullable=False)
    snapshot_id: Mapped[str] = mapped_column(String(128), nullable=False)
    seed: Mapped[int] = mapped_column(Integer, nullable=False)
    inputs_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    result_json: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class AllocationRunRecord(Base):
    __tablename__ = "stratum_allocation_runs"

    run_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    snapshot_id: Mapped[str] = mapped_column(String(128), nullable=False)
    budget_usd: Mapped[float] = mapped_column(Float, nullable=False)
    planning_mode: Mapped[str] = mapped_column(String(64), nullable=False)
    inputs_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    result_json: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class SepoliaTransferRecord(Base):
    __tablename__ = "stratum_sepolia_testnet_transfers"

    chain_tx_id: Mapped[str] = mapped_column(String(160), primary_key=True)
    tx_hash: Mapped[str] = mapped_column(String(80), index=True, nullable=False)
    chain_id: Mapped[int] = mapped_column(Integer, nullable=False)
    label: Mapped[str] = mapped_column(String(32), nullable=False)
    tx_status: Mapped[str] = mapped_column(String(32), nullable=False)
    from_address: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    to_address: Mapped[str | None] = mapped_column(String(64), index=True, nullable=True)
    value_wei: Mapped[str] = mapped_column(String(128), nullable=False)
    value_eth: Mapped[str] = mapped_column(String(64), nullable=False)
    block_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    project_id: Mapped[str | None] = mapped_column(String(256), index=True, nullable=True)
    evidence_sha256: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    payload_json: Mapped[str] = mapped_column(Text, nullable=False)
    verified_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class StratumDatabase:
    """Thin database repository for snapshots, reports, simulations, and allocations."""

    def __init__(self, database_url: str | None = None) -> None:
        url = database_url or os.environ.get("STRATUM_DATABASE_URL", "").strip()
        if not url:
            default_db = Path(__file__).resolve().parents[1] / "data" / "stratum_app.db"
            default_db.parent.mkdir(parents=True, exist_ok=True)
            url = f"sqlite:///{default_db.as_posix()}"
        self.database_url = url
        connect_args = {"check_same_thread": False} if url.startswith("sqlite") else {}
        self.engine = create_engine(url, future=True, pool_pre_ping=True, connect_args=connect_args)
        self.session_factory = sessionmaker(bind=self.engine, expire_on_commit=False)
        Base.metadata.create_all(self.engine)

    def health_check(self) -> bool:
        with Session(self.engine) as session:
            session.execute(select(1))
        return True

    def upsert_snapshot(
        self,
        *,
        snapshot_id: str,
        dataset_status: str,
        method_version: str,
        bundle_sha256: str,
        summary: dict[str, Any],
    ) -> None:
        now = datetime.now(timezone.utc)
        with self.session_factory() as session:
            existing = session.get(SnapshotRecord, snapshot_id)
            raw = json.dumps(summary, sort_keys=True, default=str)
            if existing is None:
                session.add(
                    SnapshotRecord(
                        snapshot_id=snapshot_id,
                        dataset_status=dataset_status,
                        method_version=method_version,
                        bundle_sha256=bundle_sha256,
                        summary_json=raw,
                        ingested_at=now,
                    )
                )
            else:
                existing.dataset_status = dataset_status
                existing.method_version = method_version
                existing.bundle_sha256 = bundle_sha256
                existing.summary_json = raw
                existing.ingested_at = now
            session.commit()

    def list_snapshots(self) -> list[dict[str, Any]]:
        with self.session_factory() as session:
            rows = session.scalars(select(SnapshotRecord).order_by(SnapshotRecord.snapshot_id)).all()
            return [
                {
                    "snapshot_id": r.snapshot_id,
                    "dataset_status": r.dataset_status,
                    "method_version": r.method_version,
                    "bundle_sha256": r.bundle_sha256,
                    "ingested_at": r.ingested_at.isoformat(),
                    "summary": json.loads(r.summary_json),
                }
                for r in rows
            ]

    def save_report(self, report: dict[str, Any]) -> None:
        now = datetime.now(timezone.utc)
        with self.session_factory() as session:
            session.merge(
                ReportRecord(
                    report_id=report["report_id"],
                    target_id=report["target_id"],
                    snapshot_id=report["snapshot_id"],
                    canonical_sha256=report["canonical_sha256"],
                    payload_json=json.dumps(report, sort_keys=True, default=str),
                    created_at=now,
                )
            )
            session.commit()

    def get_report(self, report_id: str) -> dict[str, Any] | None:
        with self.session_factory() as session:
            row = session.get(ReportRecord, report_id)
            return json.loads(row.payload_json) if row else None

    def list_reports(self, limit: int = 50) -> list[dict[str, Any]]:
        with self.session_factory() as session:
            rows = session.scalars(
                select(ReportRecord).order_by(ReportRecord.created_at.desc()).limit(limit)
            ).all()
            return [
                {
                    "report_id": r.report_id,
                    "target_id": r.target_id,
                    "snapshot_id": r.snapshot_id,
                    "canonical_sha256": r.canonical_sha256,
                    "created_at": r.created_at.isoformat(),
                }
                for r in rows
            ]

    def save_simulation_run(self, run_id: str, result: dict[str, Any]) -> None:
        with self.session_factory() as session:
            session.merge(
                SimulationRunRecord(
                    run_id=run_id,
                    package_id=result["package_id"],
                    snapshot_id=result["snapshot_id"],
                    seed=int(result["seed"]),
                    inputs_hash=result["inputs_hash"],
                    result_json=json.dumps(result, sort_keys=True, default=str),
                    created_at=datetime.now(timezone.utc),
                )
            )
            session.commit()

    def save_allocation_run(self, run_id: str, result: dict[str, Any]) -> None:
        with self.session_factory() as session:
            session.merge(
                AllocationRunRecord(
                    run_id=run_id,
                    snapshot_id=result["snapshot_id"],
                    budget_usd=float(result["budget_usd"]),
                    planning_mode=result["planning_mode"],
                    inputs_hash=result["inputs_hash"],
                    result_json=json.dumps(result, sort_keys=True, default=str),
                    created_at=datetime.now(timezone.utc),
                )
            )
            session.commit()

    def save_sepolia_transfer(self, record: dict[str, Any]) -> None:
        now = datetime.now(timezone.utc)
        with self.session_factory() as session:
            session.merge(
                SepoliaTransferRecord(
                    chain_tx_id=record["chain_tx_id"],
                    tx_hash=record["tx_hash"],
                    chain_id=int(record["chain_id"]),
                    label=record.get("label", "TESTNET_DEMO"),
                    tx_status=record["tx_status"],
                    from_address=record["from_address"],
                    to_address=record.get("to_address"),
                    value_wei=str(record["value_wei"]),
                    value_eth=str(record["value_eth"]),
                    block_number=record.get("block_number"),
                    project_id=record.get("project_id"),
                    evidence_sha256=record["evidence_sha256"],
                    payload_json=json.dumps(record, sort_keys=True, default=str),
                    verified_at=now,
                )
            )
            session.commit()

    def list_sepolia_transfers(self, limit: int = 100, project_id: str | None = None) -> list[dict[str, Any]]:
        with self.session_factory() as session:
            stmt = select(SepoliaTransferRecord).order_by(SepoliaTransferRecord.verified_at.desc()).limit(limit)
            if project_id:
                stmt = stmt.where(SepoliaTransferRecord.project_id == project_id)
            rows = session.scalars(stmt).all()
            return [json.loads(r.payload_json) for r in rows]

    def get_sepolia_transfer(self, tx_hash_or_id: str) -> dict[str, Any] | None:
        key = tx_hash_or_id.strip().lower()
        with self.session_factory() as session:
            row = session.get(SepoliaTransferRecord, key)
            if row is None:
                row = session.scalars(
                    select(SepoliaTransferRecord).where(SepoliaTransferRecord.tx_hash == key)
                ).first()
            return json.loads(row.payload_json) if row else None
