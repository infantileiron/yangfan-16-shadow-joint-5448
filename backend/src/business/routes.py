from fastapi import APIRouter, HTTPException

from src.config.settings import Session
from src.constants.workflow import Stage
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
