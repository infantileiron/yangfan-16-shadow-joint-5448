from fastapi import APIRouter, Depends, HTTPException

from src.config.settings import Session
from src.constants.workflow import Stage
from src.routes.dependencies import analyst, reviewer
from src.schemas.requests import FindingRequest, InspectionRequest
from src.services import inspections
from src.services.runs import require

from .benches import bench_sheet

router = APIRouter(prefix="/domain", tags=["关节返调"])


@router.get("/joint-benches/{run_id}")
def joint_benches(run_id: str):
    with Session() as db:
        run = require(db, run_id)
        if run.status != Stage.SUCCEEDED.value:
            raise HTTPException(409, "返调判别完成后才能生成工位清单。")
        return {"run_id": run_id, **bench_sheet(run.result)}


@router.post("/cross-checks/{run_id}")
def create_cross_check(run_id: str, body: InspectionRequest, account=Depends(analyst)):
    return inspections.create(run_id, body.quota, account.email)


@router.get("/cross-checks/{run_id}")
def cross_check(run_id: str):
    return inspections.detail(run_id)


@router.get("/cross-checks/{run_id}/samples")
def cross_check_samples(run_id: str):
    return inspections.blind(run_id)


@router.post("/cross-checks/{run_id}/findings")
def record_cross_check(run_id: str, body: FindingRequest, account=Depends(reviewer)):
    return inspections.record_finding(run_id, body, account.email)


@router.get("/cross-checks/{run_id}/findings")
def cross_check_findings(run_id: str):
    return inspections.findings(run_id)


@router.get("/cross-checks/{run_id}/estimate")
def cross_check_estimate(run_id: str):
    return inspections.summary(run_id)
