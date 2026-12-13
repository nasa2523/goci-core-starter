import json
from fastapi import Depends, FastAPI, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.cost_engine import run_cost_calculation
from app.database import Base, engine, get_db
from app.models import (
    AuditEvent,
    DataSource,
    Material,
    compute_record_hash,
)
from app.schemas import (
    CostRunRequest,
    CostRunResponse,
    DataSourceCreate,
    MaterialCreate,
    PriceObservationCreate,
    SupplyEdgeCreate,
)
from app.models import PriceObservation, SupplyEdge

Base.metadata.create_all(bind=engine)

app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
    description="Global Open Cost Intelligence - 全球开放成本与供应链智能系统（可信溯源底座）",
)


@app.get("/health")
def health():
    return {"status": "ok", "env": settings.app_env, "db_url": settings.database_url}


@app.post("/sources")
def create_source(payload: DataSourceCreate, db: Session = Depends(get_db)):
    rec_hash = compute_record_hash(payload.model_dump())
    obj = DataSource(**payload.model_dump(), record_hash=rec_hash)
    db.add(obj)
    db.commit()
    db.refresh(obj)
    return {"id": obj.id, "code": obj.code, "record_hash": obj.record_hash}


@app.post("/materials")
def create_material(payload: MaterialCreate, db: Session = Depends(get_db)):
    if not db.get(DataSource, payload.source_id):
        raise HTTPException(status_code=400, detail="Invalid source_id")
    rec_hash = compute_record_hash(payload.model_dump())
    obj = Material(**payload.model_dump(), record_hash=rec_hash)
    db.add(obj)
    db.flush()

    ev_data = {"sku_code": obj.sku_code, "record_hash": rec_hash}
    db.add(
        AuditEvent(
            event_type="CREATE",
            entity_table="materials",
            entity_id=str(obj.id),
            source_id=obj.source_id,
            detail_json=json.dumps(ev_data, ensure_ascii=False),
            event_hash=compute_record_hash(ev_data),
        )
    )
    db.commit()
    db.refresh(obj)
    return {"id": obj.id, "sku_code": obj.sku_code, "record_hash": obj.record_hash}


@app.get("/materials")
def list_materials(db: Session = Depends(get_db)):
    items = db.execute(select(Material)).scalars().all()
    return [
        {
            "id": m.id,
            "sku_code": m.sku_code,
            "name": m.name,
            "category": m.category,
            "unit": m.default_unit,
            "is_unknown_placeholder": m.is_unknown_placeholder,
            "record_hash": m.record_hash,
        }
        for m in items
    ]


@app.post("/supply-edges")
def create_supply_edge(payload: SupplyEdgeCreate, db: Session = Depends(get_db)):
    rec_hash = compute_record_hash(payload.model_dump())
    edge = SupplyEdge(**payload.model_dump(), record_hash=rec_hash)
    db.add(edge)
    db.commit()
    db.refresh(edge)
    return {"id": edge.id, "verification_status": edge.verification_status, "record_hash": edge.record_hash}


@app.get("/supply-edges")
def list_supply_edges(db: Session = Depends(get_db)):
    edges = db.execute(select(SupplyEdge)).scalars().all()
    return [
        {
            "id": e.id,
            "parent_material_id": e.parent_material_id,
            "child_material_id": e.child_material_id,
            "supplier_org_id": e.supplier_org_id,
            "facility_id": e.facility_id,
            "resource_id": e.resource_id,
            "qty_per_parent_unit": e.qty_per_parent_unit,
            "path_tag": e.path_tag,
            "path_share": e.path_share,
            "verification_status": e.verification_status,
            "unknown_reason": e.unknown_reason,
            "record_hash": e.record_hash,
        }
        for e in edges
    ]


@app.post("/prices")
def create_price(payload: PriceObservationCreate, db: Session = Depends(get_db)):
    rec_hash = compute_record_hash(payload.model_dump())
    obs = PriceObservation(**payload.model_dump(), record_hash=rec_hash)
    db.add(obs)
    db.commit()
    db.refresh(obs)
    return {"id": obs.id, "region_code": obs.region_code, "price_amount": obs.price_amount, "record_hash": obs.record_hash}


@app.post("/cost-runs", response_model=CostRunResponse)
def trigger_cost_run(req: CostRunRequest, db: Session = Depends(get_db)):
    try:
        run = run_cost_calculation(
            db=db,
            run_code=req.run_code,
            sku_code=req.sku_code,
            region_code=req.region_code,
            rule_code=req.rule_code,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return CostRunResponse(
        id=run.id,
        run_code=run.run_code,
        region_code=run.region_code,
        computed_unit_cost=run.computed_unit_cost,
        currency=run.currency,
        unit=run.unit,
        unknown_node_count=run.unknown_node_count,
        confidence_score=run.confidence_score,
        input_snapshot_hash=run.input_snapshot_hash,
        breakdown=json.loads(run.breakdown_json),
        created_at=run.created_at,
    )


@app.get("/audits")
def list_audits(limit: int = 50, db: Session = Depends(get_db)):
    events = db.execute(select(AuditEvent).order_by(AuditEvent.id.desc()).limit(limit)).scalars().all()
    return [
        {
            "id": ev.id,
            "event_type": ev.event_type,
            "entity_table": ev.entity_table,
            "entity_id": ev.entity_id,
            "source_id": ev.source_id,
            "event_hash": ev.event_hash,
            "detail": json.loads(ev.detail_json) if ev.detail_json else None,
            "created_at": ev.created_at,
        }
        for ev in events
    ]
