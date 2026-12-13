from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, Field


class DataSourceCreate(BaseModel):
    code: str
    name: str
    source_type: str
    uri: Optional[str] = None
    license_name: str = "CC-BY-4.0"
    reliability_score: float = Field(default=0.8, ge=0.0, le=1.0)


class MaterialCreate(BaseModel):
    sku_code: str
    name: str
    category: str
    default_unit: str = "kg"
    hs_code: Optional[str] = None
    spec_json: Optional[str] = None
    is_unknown_placeholder: bool = False
    source_id: int


class SupplyEdgeCreate(BaseModel):
    parent_material_id: int
    child_material_id: int
    supplier_org_id: int
    facility_id: Optional[int] = None
    resource_id: Optional[int] = None
    process_id: Optional[int] = None
    qty_per_parent_unit: float = Field(..., gt=0)
    unit: str = "kg"
    path_tag: str = "default"
    path_share: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    verification_status: str = "VERIFIED"
    unknown_reason: Optional[str] = None
    source_id: int


class PriceObservationCreate(BaseModel):
    material_id: int
    region_code: str
    spec_label: str = "standard"
    price_amount: float = Field(..., ge=0)
    currency: str = "CNY"
    unit: str = "kg"
    tax_included: bool = True
    tax_rate: float = 0.13
    incoterms: str = "EXW"
    verification_status: str = "VERIFIED"
    source_id: int


class CostRunRequest(BaseModel):
    run_code: str
    sku_code: str
    region_code: str = "CN-EAST"
    rule_code: str = "DEFAULT_DAG_SUM"


class CostRunResponse(BaseModel):
    id: int
    run_code: str
    region_code: str
    computed_unit_cost: float
    currency: str
    unit: str
    unknown_node_count: int
    confidence_score: float
    input_snapshot_hash: str
    breakdown: Any
    created_at: datetime

    class Config:
        from_attributes = True
