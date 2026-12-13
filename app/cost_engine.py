import hashlib
import json
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    AuditEvent,
    CostRule,
    CostRun,
    Material,
    PriceObservation,
    SupplyEdge,
    TransportRoute,
    VerificationStatus,
    compute_record_hash,
)


@dataclass
class TraceNode:
    material_id: int
    sku_code: str
    material_name: str
    region_code: str
    qty_per_root: float
    unit_price: Optional[float]
    subtotal_cost: float
    verification_status: str
    path_tag: str
    edge_id: Optional[int] = None
    record_hash: Optional[str] = None
    note: Optional[str] = None
    children: List["TraceNode"] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "material_id": self.material_id,
            "sku_code": self.sku_code,
            "material_name": self.material_name,
            "region_code": self.region_code,
            "qty_per_root": round(self.qty_per_root, 6),
            "unit_price": round(self.unit_price, 6) if self.unit_price is not None else None,
            "subtotal_cost": round(self.subtotal_cost, 6),
            "verification_status": self.verification_status,
            "path_tag": self.path_tag,
            "edge_id": self.edge_id,
            "record_hash": self.record_hash,
            "note": self.note,
            "children": [c.to_dict() for c in self.children],
        }


def get_latest_price(
    db: Session,
    material_id: int,
    region_code: str,
    spec_label: Optional[str] = None,
) -> Optional[PriceObservation]:
    stmt = (
        select(PriceObservation)
        .where(
            PriceObservation.material_id == material_id,
            PriceObservation.region_code == region_code,
            PriceObservation.verification_status != VerificationStatus.UNKNOWN.value,
        )
        .order_by(PriceObservation.observed_at.desc(), PriceObservation.id.desc())
    )
    if spec_label:
        exact = db.execute(stmt.where(PriceObservation.spec_label == spec_label)).scalars().first()
        if exact:
            return exact

    regional = db.execute(stmt).scalars().first()
    if regional:
        return regional

    fallback_stmt = (
        select(PriceObservation)
        .where(
            PriceObservation.material_id == material_id,
            PriceObservation.verification_status != VerificationStatus.UNKNOWN.value,
        )
        .order_by(PriceObservation.observed_at.desc(), PriceObservation.id.desc())
    )
    return db.execute(fallback_stmt).scalars().first()


def get_route_cost(
    db: Session,
    origin_region: str,
    dest_region: str,
    qty: float,
) -> float:
    if not origin_region or not dest_region or origin_region == dest_region:
        return 0.0
    route = (
        db.execute(
            select(TransportRoute).where(
                TransportRoute.origin_region == origin_region,
                TransportRoute.dest_region == dest_region,
            )
        )
        .scalars()
        .first()
    )
    if not route:
        return 0.0
    base_freight = qty * route.cost_per_unit
    levy = qty * route.regional_levy
    tariff = base_freight * route.tariff_rate
    return base_freight + levy + tariff


def evaluate_material_cost(
    db: Session,
    material_id: int,
    region_code: str,
    required_qty: float = 1.0,
    path_tag: str = "root",
    edge: Optional[SupplyEdge] = None,
    visited_stack: Optional[Set[int]] = None,
    snapshot_hashes: Optional[List[str]] = None,
    unknown_counter: Optional[List[int]] = None,
    verified_counter: Optional[List[int]] = None,
) -> TraceNode:
    if visited_stack is None:
        visited_stack = set()
    if snapshot_hashes is None:
        snapshot_hashes = []
    if unknown_counter is None:
        unknown_counter = [0]
    if verified_counter is None:
        verified_counter = [0]

    mat = db.get(Material, material_id)
    if not mat:
        raise ValueError(f"Material id={material_id} not found")

    snapshot_hashes.append(mat.record_hash)
    if edge is not None:
        snapshot_hashes.append(edge.record_hash)

    is_unknown = (
        mat.is_unknown_placeholder
        or (edge is not None and edge.verification_status == VerificationStatus.UNKNOWN.value)
    )
    if is_unknown:
        unknown_counter[0] += 1
        note = edge.unknown_reason if (edge and edge.unknown_reason) else "上游节点状态为 UNKNOWN，未编造数据"
        return TraceNode(
            material_id=mat.id,
            sku_code=mat.sku_code,
            material_name=mat.name,
            region_code=region_code,
            qty_per_root=required_qty,
            unit_price=None,
            subtotal_cost=0.0,
            verification_status=VerificationStatus.UNKNOWN.value,
            path_tag=path_tag,
            edge_id=edge.id if edge else None,
            record_hash=mat.record_hash,
            note=note,
            children=[],
        )

    if mat.id in visited_stack:
        return TraceNode(
            material_id=mat.id,
            sku_code=mat.sku_code,
            material_name=mat.name,
            region_code=region_code,
            qty_per_root=required_qty,
            unit_price=None,
            subtotal_cost=0.0,
            verification_status=VerificationStatus.DISPUTED.value,
            path_tag=path_tag,
            edge_id=edge.id if edge else None,
            record_hash=mat.record_hash,
            note="检测到供应链图谱环路，已截断防止死循环",
            children=[],
        )

    next_stack = set(visited_stack)
    next_stack.add(mat.id)

    edges = (
        db.execute(select(SupplyEdge).where(SupplyEdge.parent_material_id == mat.id))
        .scalars()
        .all()
    )

    if edges:
        child_nodes: List[TraceNode] = []
        total_children_cost = 0.0

        grouped_by_tag: Dict[str, List[SupplyEdge]] = {}
        for e in edges:
            grouped_by_tag.setdefault(e.path_tag or "default", []).append(e)

        tag_count = len(grouped_by_tag)
        for tag, tag_edges in grouped_by_tag.items():
            tag_weight = 1.0 / tag_count
            for e in tag_edges:
                share = e.path_share if e.path_share is not None else 1.0
                child_req_qty = required_qty * e.qty_per_parent_unit * tag_weight * share
                child_region = e.facility.region_code if (e.facility and e.facility.region_code) else region_code
                c_node = evaluate_material_cost(
                    db=db,
                    material_id=e.child_material_id,
                    region_code=child_region,
                    required_qty=child_req_qty,
                    path_tag=f"{tag}({share})",
                    edge=e,
                    visited_stack=next_stack,
                    snapshot_hashes=snapshot_hashes,
                    unknown_counter=unknown_counter,
                    verified_counter=verified_counter,
                )
                route_extra = get_route_cost(db, child_region, region_code, child_req_qty)
                c_node.subtotal_cost += route_extra
                child_nodes.append(c_node)
                total_children_cost += c_node.subtotal_cost

        unit_eff_price = total_children_cost / required_qty if required_qty > 0 else 0.0
        verified_counter[0] += 1
        return TraceNode(
            material_id=mat.id,
            sku_code=mat.sku_code,
            material_name=mat.name,
            region_code=region_code,
            qty_per_root=required_qty,
            unit_price=unit_eff_price,
            subtotal_cost=total_children_cost,
            verification_status=VerificationStatus.VERIFIED.value,
            path_tag=path_tag,
            edge_id=edge.id if edge else None,
            record_hash=mat.record_hash,
            note="由多路径上游原料与运输成本汇总",
            children=child_nodes,
        )

    obs = get_latest_price(db, mat.id, region_code)
    if obs:
        snapshot_hashes.append(obs.record_hash)
        effective_unit_price = obs.price_amount
        subtotal = required_qty * effective_unit_price
        verified_counter[0] += 1
        return TraceNode(
            material_id=mat.id,
            sku_code=mat.sku_code,
            material_name=mat.name,
            region_code=obs.region_code,
            qty_per_root=required_qty,
            unit_price=effective_unit_price,
            subtotal_cost=subtotal,
            verification_status=obs.verification_status,
            path_tag=path_tag,
            edge_id=edge.id if edge else None,
            record_hash=obs.record_hash,
            note=f"价格观测 [{obs.spec_label}, {obs.incoterms}, {obs.currency}/{obs.unit}]",
            children=[],
        )

    unknown_counter[0] += 1
    return TraceNode(
        material_id=mat.id,
        sku_code=mat.sku_code,
        material_name=mat.name,
        region_code=region_code,
        qty_per_root=required_qty,
        unit_price=None,
        subtotal_cost=0.0,
        verification_status=VerificationStatus.UNKNOWN.value,
        path_tag=path_tag,
        edge_id=edge.id if edge else None,
        record_hash=mat.record_hash,
        note="缺少可验证价格观测记录，标记为 UNKNOWN",
        children=[],
    )


def run_cost_calculation(
    db: Session,
    run_code: str,
    sku_code: str,
    region_code: str = "CN-EAST",
    rule_code: str = "DEFAULT_DAG_SUM",
) -> CostRun:
    mat = db.execute(select(Material).where(Material.sku_code == sku_code)).scalars().first()
    if not mat:
        raise ValueError(f"SKU '{sku_code}' not found")

    rule = (
        db.execute(
            select(CostRule)
            .where(CostRule.rule_code == rule_code, CostRule.is_active.is_(True))
            .order_by(CostRule.id.desc())
        )
        .scalars()
        .first()
    )
    if not rule:
        raise ValueError(f"Active CostRule '{rule_code}' not found")

    snapshot_hashes: List[str] = [rule.record_hash]
    unknown_counter: List[int] = [0]
    verified_counter: List[int] = [0]

    root_trace = evaluate_material_cost(
        db=db,
        material_id=mat.id,
        region_code=region_code,
        required_qty=1.0,
        path_tag="root",
        snapshot_hashes=snapshot_hashes,
        unknown_counter=unknown_counter,
        verified_counter=verified_counter,
    )

    snapshot_hash = hashlib.sha256(
        "|".join(snapshot_hashes).encode("utf-8")
    ).hexdigest()

    total_nodes = verified_counter[0] + unknown_counter[0]
    confidence_score = round(verified_counter[0] / total_nodes, 4) if total_nodes > 0 else 0.0

    cost_run = CostRun(
        run_code=run_code,
        material_id=mat.id,
        region_code=region_code,
        rule_id=rule.id,
        computed_unit_cost=round(root_trace.subtotal_cost, 6),
        currency="CNY",
        unit=mat.default_unit,
        unknown_node_count=unknown_counter[0],
        confidence_score=confidence_score,
        breakdown_json=json.dumps(root_trace.to_dict(), ensure_ascii=False),
        input_snapshot_hash=snapshot_hash,
    )
    db.add(cost_run)
    db.flush()

    audit_payload = {
        "run_code": run_code,
        "sku_code": sku_code,
        "region_code": region_code,
        "computed_unit_cost": cost_run.computed_unit_cost,
        "unknown_node_count": cost_run.unknown_node_count,
        "input_snapshot_hash": snapshot_hash,
    }
    audit = AuditEvent(
        event_type="COST_RUN",
        entity_table="cost_runs",
        entity_id=str(cost_run.id),
        actor="cost_engine_v1",
        source_id=rule.source_id,
        detail_json=json.dumps(audit_payload, ensure_ascii=False),
        event_hash=compute_record_hash(audit_payload),
    )
    db.add(audit)
    db.commit()
    db.refresh(cost_run)
    return cost_run
