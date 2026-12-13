from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import Base, SessionLocal, engine
from app.models import (
    CostRule,
    DataSource,
    Facility,
    Material,
    Organization,
    PriceObservation,
    Resource,
    SupplyEdge,
    TransportRoute,
    VerificationStatus,
    compute_record_hash,
)


def _get_or_create_source(db: Session, code: str, name: str, source_type: str, reliability: float) -> DataSource:
    existing = db.execute(select(DataSource).where(DataSource.code == code)).scalars().first()
    if existing:
        return existing
    payload = {"code": code, "name": name, "source_type": source_type, "reliability": reliability}
    obj = DataSource(
        code=code,
        name=name,
        source_type=source_type,
        reliability_score=reliability,
        record_hash=compute_record_hash(payload),
    )
    db.add(obj)
    db.flush()
    return obj


def seed():
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        if db.execute(select(Material).where(Material.sku_code == "PAPER-COATED-157")).scalars().first():
            print("Seed data already exists. Skipping.")
            return

        src_gov = _get_or_create_source(db, "SRC-GOV-01", "公开工业与贸易统计", "gov_open", 0.9)
        src_mkt = _get_or_create_source(db, "SRC-MKT-01", "大宗商品行情观测", "api", 0.85)
        src_unk = _get_or_create_source(db, "SRC-UNK-00", "未知上游占位源（严禁编造）", "unknown_placeholder", 0.0)

        org_mill = Organization(
            org_code="ORG-MILL-01",
            name="华东特种造纸厂",
            org_type="manufacturer",
            country_code="CN",
            source_id=src_gov.id,
            record_hash=compute_record_hash({"org_code": "ORG-MILL-01", "name": "华东特种造纸厂"}),
        )
        org_pulp_a = Organization(
            org_code="ORG-PULP-BR",
            name="南美阔叶浆出口商A",
            org_type="supplier",
            country_code="BR",
            source_id=src_mkt.id,
            record_hash=compute_record_hash({"org_code": "ORG-PULP-BR", "name": "南美阔叶浆出口商A"}),
        )
        org_pulp_b = Organization(
            org_code="ORG-PULP-CN",
            name="国内本色/化机浆供应商B",
            org_type="supplier",
            country_code="CN",
            source_id=src_mkt.id,
            record_hash=compute_record_hash({"org_code": "ORG-PULP-CN", "name": "国内本色/化机浆供应商B"}),
        )
        org_mineral = Organization(
            org_code="ORG-MIN-01",
            name="重质碳酸钙/高岭土矿业公司",
            org_type="supplier",
            country_code="CN",
            source_id=src_gov.id,
            record_hash=compute_record_hash({"org_code": "ORG-MIN-01", "name": "重质碳酸钙/高岭土矿业公司"}),
        )
        org_chem = Organization(
            org_code="ORG-CHEM-01",
            name="石化涂布助剂供应商",
            org_type="supplier",
            country_code="CN",
            source_id=src_mkt.id,
            record_hash=compute_record_hash({"org_code": "ORG-CHEM-01", "name": "石化涂布助剂供应商"}),
        )
        org_unknown = Organization(
            org_code="ORG-UNKNOWN",
            name="未知上游主体（待核查）",
            org_type="unknown",
            country_code="UN",
            is_unknown_placeholder=True,
            source_id=src_unk.id,
            record_hash=compute_record_hash({"org_code": "ORG-UNKNOWN", "status": "UNKNOWN"}),
        )
        db.add_all([org_mill, org_pulp_a, org_pulp_b, org_mineral, org_chem, org_unknown])
        db.flush()

        fac_mill = Facility(
            facility_code="FAC-MILL-CN-EAST",
            name="华东涂布造纸基地",
            facility_type="mill",
            organization_id=org_mill.id,
            region_code="CN-EAST",
            source_id=src_gov.id,
            record_hash=compute_record_hash({"facility_code": "FAC-MILL-CN-EAST"}),
        )
        fac_pulp_br = Facility(
            facility_code="FAC-PULP-BR-01",
            name="巴西制浆厂",
            facility_type="mill",
            organization_id=org_pulp_a.id,
            region_code="BR-SOUTH",
            source_id=src_mkt.id,
            record_hash=compute_record_hash({"facility_code": "FAC-PULP-BR-01"}),
        )
        fac_pulp_cn = Facility(
            facility_code="FAC-PULP-CN-01",
            name="国内制浆厂",
            facility_type="mill",
            organization_id=org_pulp_b.id,
            region_code="CN-SOUTH",
            source_id=src_mkt.id,
            record_hash=compute_record_hash({"facility_code": "FAC-PULP-CN-01"}),
        )
        fac_mine = Facility(
            facility_code="FAC-MINE-CA-01",
            name="非金属矿山（碳酸钙/高岭土）",
            facility_type="mine",
            organization_id=org_mineral.id,
            region_code="CN-CENTRAL",
            source_id=src_gov.id,
            record_hash=compute_record_hash({"facility_code": "FAC-MINE-CA-01"}),
        )
        fac_chem = Facility(
            facility_code="FAC-CHEM-PETRO-01",
            name="石化助剂装置",
            facility_type="refinery",
            organization_id=org_chem.id,
            region_code="CN-EAST",
            source_id=src_mkt.id,
            record_hash=compute_record_hash({"facility_code": "FAC-CHEM-PETRO-01"}),
        )
        db.add_all([fac_mill, fac_pulp_br, fac_pulp_cn, fac_mine, fac_chem])
        db.flush()

        res_forest_br = Resource(
            code="RES-FOREST-BR",
            name="南美人工林木纤维资源",
            resource_type="forestry",
            region_code="BR-SOUTH",
            source_id=src_mkt.id,
            record_hash=compute_record_hash({"code": "RES-FOREST-BR"}),
        )
        res_mine_ca = Resource(
            code="RES-MINE-CA",
            name="非金属矿物填料矿藏",
            resource_type="mining",
            region_code="CN-CENTRAL",
            source_id=src_gov.id,
            record_hash=compute_record_hash({"code": "RES-MINE-CA"}),
        )
        res_petro = Resource(
            code="RES-PETRO-01",
            name="石油/天然气化工原料",
            resource_type="fossil",
            region_code="CN-EAST",
            source_id=src_mkt.id,
            record_hash=compute_record_hash({"code": "RES-PETRO-01"}),
        )
        db.add_all([res_forest_br, res_mine_ca, res_petro])
        db.flush()

        m_coated = Material(
            sku_code="PAPER-COATED-157",
            name="铜版纸（157gsm 示例）",
            category="finished_paper",
            default_unit="kg",
            source_id=src_gov.id,
            record_hash=compute_record_hash({"sku_code": "PAPER-COATED-157"}),
        )
        m_pulp = Material(
            sku_code="MAT-WOOD-PULP",
            name="木浆",
            category="pulp",
            default_unit="kg",
            source_id=src_mkt.id,
            record_hash=compute_record_hash({"sku_code": "MAT-WOOD-PULP"}),
        )
        m_filler = Material(
            sku_code="MAT-MINERAL-FILLER",
            name="矿物填料（碳酸钙/高岭土）",
            category="mineral",
            default_unit="kg",
            source_id=src_gov.id,
            record_hash=compute_record_hash({"sku_code": "MAT-MINERAL-FILLER"}),
        )
        m_chem = Material(
            sku_code="MAT-CHEM-ADDITIVE",
            name="化工助剂（胶乳/施胶/涂布助剂）",
            category="chemical",
            default_unit="kg",
            source_id=src_mkt.id,
            record_hash=compute_record_hash({"sku_code": "MAT-CHEM-ADDITIVE"}),
        )
        m_unknown_sub = Material(
            sku_code="MAT-UNKNOWN-SUB",
            name="未披露特种助剂上游",
            category="unknown",
            default_unit="kg",
            is_unknown_placeholder=True,
            source_id=src_unk.id,
            record_hash=compute_record_hash({"sku_code": "MAT-UNKNOWN-SUB", "status": "UNKNOWN"}),
        )
        db.add_all([m_coated, m_pulp, m_filler, m_chem, m_unknown_sub])
        db.flush()

        edges = [
            SupplyEdge(
                parent_material_id=m_coated.id,
                child_material_id=m_pulp.id,
                supplier_org_id=org_pulp_a.id,
                facility_id=fac_pulp_br.id,
                resource_id=res_forest_br.id,
                qty_per_parent_unit=0.65,
                path_tag="pulp_path_A_imported",
                path_share=0.6,
                verification_status=VerificationStatus.VERIFIED.value,
                source_id=src_mkt.id,
                record_hash=compute_record_hash({"edge": "coated->pulp-A"}),
            ),
            SupplyEdge(
                parent_material_id=m_coated.id,
                child_material_id=m_pulp.id,
                supplier_org_id=org_pulp_b.id,
                facility_id=fac_pulp_cn.id,
                resource_id=res_forest_br.id,
                qty_per_parent_unit=0.65,
                path_tag="pulp_path_B_domestic",
                path_share=0.4,
                verification_status=VerificationStatus.ESTIMATED.value,
                source_id=src_mkt.id,
                record_hash=compute_record_hash({"edge": "coated->pulp-B"}),
            ),
            SupplyEdge(
                parent_material_id=m_coated.id,
                child_material_id=m_filler.id,
                supplier_org_id=org_mineral.id,
                facility_id=fac_mine.id,
                resource_id=res_mine_ca.id,
                qty_per_parent_unit=0.25,
                path_tag="filler_main",
                path_share=1.0,
                verification_status=VerificationStatus.VERIFIED.value,
                source_id=src_gov.id,
                record_hash=compute_record_hash({"edge": "coated->filler"}),
            ),
            SupplyEdge(
                parent_material_id=m_coated.id,
                child_material_id=m_chem.id,
                supplier_org_id=org_chem.id,
                facility_id=fac_chem.id,
                resource_id=res_petro.id,
                qty_per_parent_unit=0.15,
                path_tag="chem_main",
                path_share=1.0,
                verification_status=VerificationStatus.VERIFIED.value,
                source_id=src_mkt.id,
                record_hash=compute_record_hash({"edge": "coated->chem"}),
            ),
            SupplyEdge(
                parent_material_id=m_chem.id,
                child_material_id=m_unknown_sub.id,
                supplier_org_id=org_unknown.id,
                facility_id=None,
                resource_id=None,
                qty_per_parent_unit=0.05,
                path_tag="unknown_upstream",
                path_share=1.0,
                verification_status=VerificationStatus.UNKNOWN.value,
                unknown_reason="供应商未披露上游精细化工中间体来源",
                source_id=src_unk.id,
                record_hash=compute_record_hash({"edge": "chem->unknown_sub"}),
            ),
        ]
        db.add_all(edges)

        prices = [
            PriceObservation(
                material_id=m_pulp.id,
                region_code="BR-SOUTH",
                spec_label="漂白阔叶浆-CIF折算",
                price_amount=4.80,
                currency="CNY",
                unit="kg",
                incoterms="CIF",
                source_id=src_mkt.id,
                record_hash=compute_record_hash({"price": "pulp-BR", "val": 4.80}),
            ),
            PriceObservation(
                material_id=m_pulp.id,
                region_code="CN-SOUTH",
                spec_label="国内木浆-出厂",
                price_amount=5.10,
                currency="CNY",
                unit="kg",
                incoterms="EXW",
                source_id=src_mkt.id,
                record_hash=compute_record_hash({"price": "pulp-CN", "val": 5.10}),
            ),
            PriceObservation(
                material_id=m_filler.id,
                region_code="CN-CENTRAL",
                spec_label="超细重钙/高岭土",
                price_amount=1.20,
                currency="CNY",
                unit="kg",
                incoterms="EXW",
                source_id=src_gov.id,
                record_hash=compute_record_hash({"price": "filler-CN", "val": 1.20}),
            ),
            PriceObservation(
                material_id=m_chem.id,
                region_code="CN-EAST",
                spec_label="涂布胶乳与助剂",
                price_amount=8.50,
                currency="CNY",
                unit="kg",
                incoterms="EXW",
                source_id=src_mkt.id,
                record_hash=compute_record_hash({"price": "chem-CN", "val": 8.50}),
            ),
        ]
        db.add_all(prices)

        routes = [
            TransportRoute(
                route_code="RT-BR-CN-EAST",
                origin_region="BR-SOUTH",
                dest_region="CN-EAST",
                transport_mode="ocean",
                cost_per_unit=0.45,
                tariff_rate=0.02,
                source_id=src_mkt.id,
                record_hash=compute_record_hash({"route": "RT-BR-CN-EAST"}),
            ),
            TransportRoute(
                route_code="RT-CN-SOUTH-CN-EAST",
                origin_region="CN-SOUTH",
                dest_region="CN-EAST",
                transport_mode="road",
                cost_per_unit=0.22,
                tariff_rate=0.0,
                source_id=src_mkt.id,
                record_hash=compute_record_hash({"route": "RT-CN-SOUTH-CN-EAST"}),
            ),
            TransportRoute(
                route_code="RT-CN-CENTRAL-CN-EAST",
                origin_region="CN-CENTRAL",
                dest_region="CN-EAST",
                transport_mode="rail",
                cost_per_unit=0.18,
                tariff_rate=0.0,
                source_id=src_gov.id,
                record_hash=compute_record_hash({"route": "RT-CN-CENTRAL-CN-EAST"}),
            ),
        ]
        db.add_all(routes)

        rule = CostRule(
            rule_code="DEFAULT_DAG_SUM",
            version="v0.1.0",
            name="多路径供应链 DAG 成本汇总与未知项隔离规则",
            formula_type="recursive_dag_sum",
            params_json='{"unknown_policy": "mark_unknown_no_fabrication"}',
            is_active=True,
            source_id=src_gov.id,
            record_hash=compute_record_hash({"rule_code": "DEFAULT_DAG_SUM", "version": "v0.1.0"}),
        )
        db.add(rule)

        db.commit()
        print("Seeded GOCI coated paper sample graph successfully.")
    finally:
        db.close()


if __name__ == "__main__":
    seed()
