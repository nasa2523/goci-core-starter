import hashlib
import json
from datetime import datetime, timezone
from enum import Enum
from typing import Optional

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def compute_record_hash(payload: dict) -> str:
    canonical = json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class VerificationStatus(str, Enum):
    VERIFIED = "VERIFIED"
    ESTIMATED = "ESTIMATED"
    UNKNOWN = "UNKNOWN"
    DISPUTED = "DISPUTED"


class DataSource(Base):
    __tablename__ = "data_sources"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    source_type: Mapped[str] = mapped_column(String(64), nullable=False)
    uri: Mapped[Optional[str]] = mapped_column(String(500))
    license_name: Mapped[str] = mapped_column(String(128), default="CC-BY-4.0")
    reliability_score: Mapped[float] = mapped_column(Float, default=0.8)
    raw_payload_hash: Mapped[Optional[str]] = mapped_column(String(64))
    record_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Material(Base):
    __tablename__ = "materials"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    sku_code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    category: Mapped[str] = mapped_column(String(100), nullable=False)
    default_unit: Mapped[str] = mapped_column(String(32), default="kg")
    hs_code: Mapped[Optional[str]] = mapped_column(String(32))
    spec_json: Mapped[Optional[str]] = mapped_column(Text)
    is_unknown_placeholder: Mapped[bool] = mapped_column(Boolean, default=False)
    source_id: Mapped[int] = mapped_column(ForeignKey("data_sources.id"), nullable=False)
    record_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Resource(Base):
    __tablename__ = "resources"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    resource_type: Mapped[str] = mapped_column(String(64), nullable=False)
    region_code: Mapped[str] = mapped_column(String(64), nullable=False)
    lat: Mapped[Optional[float]] = mapped_column(Float)
    lon: Mapped[Optional[float]] = mapped_column(Float)
    is_unknown_placeholder: Mapped[bool] = mapped_column(Boolean, default=False)
    source_id: Mapped[int] = mapped_column(ForeignKey("data_sources.id"), nullable=False)
    record_hash: Mapped[str] = mapped_column(String(64), nullable=False)


class Organization(Base):
    __tablename__ = "organizations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    org_code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    org_type: Mapped[str] = mapped_column(String(64), nullable=False)
    country_code: Mapped[str] = mapped_column(String(16), nullable=False)
    registration_id: Mapped[Optional[str]] = mapped_column(String(128))
    is_unknown_placeholder: Mapped[bool] = mapped_column(Boolean, default=False)
    source_id: Mapped[int] = mapped_column(ForeignKey("data_sources.id"), nullable=False)
    record_hash: Mapped[str] = mapped_column(String(64), nullable=False)


class Facility(Base):
    __tablename__ = "facilities"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    facility_code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    facility_type: Mapped[str] = mapped_column(String(64), nullable=False)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    region_code: Mapped[str] = mapped_column(String(64), nullable=False)
    address: Mapped[Optional[str]] = mapped_column(String(300))
    lat: Mapped[Optional[float]] = mapped_column(Float)
    lon: Mapped[Optional[float]] = mapped_column(Float)
    is_unknown_placeholder: Mapped[bool] = mapped_column(Boolean, default=False)
    source_id: Mapped[int] = mapped_column(ForeignKey("data_sources.id"), nullable=False)
    record_hash: Mapped[str] = mapped_column(String(64), nullable=False)

    organization: Mapped["Organization"] = relationship("Organization")


class Process(Base):
    __tablename__ = "processes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    process_code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    process_type: Mapped[str] = mapped_column(String(64), nullable=False)
    facility_id: Mapped[Optional[int]] = mapped_column(ForeignKey("facilities.id"))
    output_material_id: Mapped[int] = mapped_column(ForeignKey("materials.id"), nullable=False)
    yield_rate: Mapped[float] = mapped_column(Float, default=1.0)
    unit_processing_cost: Mapped[float] = mapped_column(Float, default=0.0)
    currency: Mapped[str] = mapped_column(String(8), default="CNY")
    source_id: Mapped[int] = mapped_column(ForeignKey("data_sources.id"), nullable=False)
    record_hash: Mapped[str] = mapped_column(String(64), nullable=False)


class SupplyEdge(Base):
    __tablename__ = "supply_edges"
    __table_args__ = (
        UniqueConstraint(
            "parent_material_id",
            "child_material_id",
            "supplier_org_id",
            "facility_id",
            "path_tag",
            name="uq_supply_edge_path",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    parent_material_id: Mapped[int] = mapped_column(ForeignKey("materials.id"), nullable=False, index=True)
    child_material_id: Mapped[int] = mapped_column(ForeignKey("materials.id"), nullable=False, index=True)
    supplier_org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    facility_id: Mapped[Optional[int]] = mapped_column(ForeignKey("facilities.id"))
    resource_id: Mapped[Optional[int]] = mapped_column(ForeignKey("resources.id"))
    process_id: Mapped[Optional[int]] = mapped_column(ForeignKey("processes.id"))

    qty_per_parent_unit: Mapped[float] = mapped_column(Float, nullable=False)
    unit: Mapped[str] = mapped_column(String(32), default="kg")
    path_tag: Mapped[str] = mapped_column(String(64), default="default")
    path_share: Mapped[Optional[float]] = mapped_column(Float)
    verification_status: Mapped[str] = mapped_column(
        String(32), default=VerificationStatus.VERIFIED.value, nullable=False
    )
    unknown_reason: Mapped[Optional[str]] = mapped_column(String(300))
    source_id: Mapped[int] = mapped_column(ForeignKey("data_sources.id"), nullable=False)
    record_hash: Mapped[str] = mapped_column(String(64), nullable=False)


class PriceObservation(Base):
    __tablename__ = "price_observations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    material_id: Mapped[int] = mapped_column(ForeignKey("materials.id"), nullable=False, index=True)
    region_code: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    spec_label: Mapped[str] = mapped_column(String(128), default="standard")
    price_amount: Mapped[float] = mapped_column(Float, nullable=False)
    currency: Mapped[str] = mapped_column(String(8), default="CNY")
    unit: Mapped[str] = mapped_column(String(32), default="kg")
    tax_included: Mapped[bool] = mapped_column(Boolean, default=True)
    tax_rate: Mapped[float] = mapped_column(Float, default=0.13)
    incoterms: Mapped[str] = mapped_column(String(32), default="EXW")
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    verification_status: Mapped[str] = mapped_column(String(32), default=VerificationStatus.VERIFIED.value)
    source_id: Mapped[int] = mapped_column(ForeignKey("data_sources.id"), nullable=False)
    record_hash: Mapped[str] = mapped_column(String(64), nullable=False)


class Transaction(Base):
    __tablename__ = "transactions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    tx_code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    material_id: Mapped[int] = mapped_column(ForeignKey("materials.id"), nullable=False)
    seller_org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    buyer_org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    origin_region: Mapped[str] = mapped_column(String(64), nullable=False)
    dest_region: Mapped[str] = mapped_column(String(64), nullable=False)
    quantity: Mapped[float] = mapped_column(Float, nullable=False)
    unit: Mapped[str] = mapped_column(String(32), default="kg")
    unit_price: Mapped[float] = mapped_column(Float, nullable=False)
    currency: Mapped[str] = mapped_column(String(8), default="CNY")
    tax_amount: Mapped[float] = mapped_column(Float, default=0.0)
    traded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    verification_status: Mapped[str] = mapped_column(String(32), default=VerificationStatus.VERIFIED.value)
    source_id: Mapped[int] = mapped_column(ForeignKey("data_sources.id"), nullable=False)
    record_hash: Mapped[str] = mapped_column(String(64), nullable=False)


class TransportRoute(Base):
    __tablename__ = "transport_routes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    route_code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    origin_region: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    dest_region: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    transport_mode: Mapped[str] = mapped_column(String(32), nullable=False)
    carrier_org_id: Mapped[Optional[int]] = mapped_column(ForeignKey("organizations.id"))
    cost_per_unit: Mapped[float] = mapped_column(Float, nullable=False)
    unit: Mapped[str] = mapped_column(String(32), default="kg")
    currency: Mapped[str] = mapped_column(String(8), default="CNY")
    tariff_rate: Mapped[float] = mapped_column(Float, default=0.0)
    regional_levy: Mapped[float] = mapped_column(Float, default=0.0)
    source_id: Mapped[int] = mapped_column(ForeignKey("data_sources.id"), nullable=False)
    record_hash: Mapped[str] = mapped_column(String(64), nullable=False)


class CostRule(Base):
    __tablename__ = "cost_rules"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    rule_code: Mapped[str] = mapped_column(String(64), nullable=False)
    version: Mapped[str] = mapped_column(String(32), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    formula_type: Mapped[str] = mapped_column(String(64), default="recursive_dag_sum")
    params_json: Mapped[Optional[str]] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    source_id: Mapped[int] = mapped_column(ForeignKey("data_sources.id"), nullable=False)
    record_hash: Mapped[str] = mapped_column(String(64), nullable=False)


class CostRun(Base):
    __tablename__ = "cost_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    run_code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    material_id: Mapped[int] = mapped_column(ForeignKey("materials.id"), nullable=False)
    region_code: Mapped[str] = mapped_column(String(64), nullable=False)
    rule_id: Mapped[int] = mapped_column(ForeignKey("cost_rules.id"), nullable=False)
    computed_unit_cost: Mapped[float] = mapped_column(Float, nullable=False)
    currency: Mapped[str] = mapped_column(String(8), default="CNY")
    unit: Mapped[str] = mapped_column(String(32), default="kg")
    unknown_node_count: Mapped[int] = mapped_column(Integer, default=0)
    confidence_score: Mapped[float] = mapped_column(Float, default=0.0)
    breakdown_json: Mapped[str] = mapped_column(Text, nullable=False)
    input_snapshot_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class AuditEvent(Base):
    __tablename__ = "audit_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    entity_table: Mapped[str] = mapped_column(String(64), nullable=False)
    entity_id: Mapped[str] = mapped_column(String(64), nullable=False)
    actor: Mapped[str] = mapped_column(String(128), default="system")
    source_id: Mapped[Optional[int]] = mapped_column(ForeignKey("data_sources.id"))
    detail_json: Mapped[Optional[str]] = mapped_column(Text)
    event_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
