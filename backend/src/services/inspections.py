from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from src.business.inspection import blind_sheet, build_plan, estimate, population, seed_for
from src.config.settings import Session
from src.constants.workflow import Decision, Stage
from src.models.inspection import Finding, Inspection
from src.schemas.resources import finding_view, inspection_view
from src.services import reviews, runs
from src.services.audit import record


def lookup(db, run_id):
    return db.scalar(select(Inspection).where(Inspection.run_id == run_id))


def require(db, run_id):
    inspection = lookup(db, run_id)
    if inspection is None:
        raise HTTPException(409, "请先生成收班抽检。")
    return inspection


def _findings(db, run_id):
    return list(db.scalars(select(Finding).where(Finding.run_id == run_id).order_by(Finding.sample_id)))


def _verdicts(db, run_id):
    return {finding.sample_id: finding.verdict for finding in _findings(db, run_id)}


def _assert_open(db, run):
    if run.status != Stage.SUCCEEDED.value:
        raise HTTPException(409, "返调判别完成后才能收班抽检。")
    review = reviews.lookup(db, run.id)
    if review is None or review.decision != Decision.APPROVE.value:
        raise HTTPException(409, "复核员签发交接单后才能收班抽检。")


def _design(db, run, quota):
    approved = reviews.lookup(db, run.id).samples
    rows = population(run.result["rows"], approved)
    if not rows:
        raise HTTPException(422, "已签发的交接单中没有可抽检的松铆或紧铆件。")
    seed = seed_for(run.id, quota)
    return seed, build_plan(rows, quota, seed)


def create(run_id, quota, actor):
    """按固定名额生成一次抽检设计。已存在则原样沿用，重试不重复发单。"""
    with Session.begin() as db:
        run = runs.require(db, run_id)
        _assert_open(db, run)
        existing = lookup(db, run_id)
        if existing is not None:
            if existing.quota != quota:
                raise HTTPException(409, "此计算单已有收班抽检，名额不可改变。")
            return {**inspection_view(existing), "created": False}

        seed, plan = _design(db, run, quota)
        inspection = Inspection(run_id=run_id, quota=quota, seed=seed, plan=plan, author=actor)
        try:
            with db.begin_nested():
                db.add(inspection)
                db.flush()
        except IntegrityError:
            existing = lookup(db, run_id)
            if existing is None:
                raise
            return {**inspection_view(existing), "created": False}
        record(db, actor, "inspection_created", run_id)
        return {**inspection_view(inspection), "created": True}


def blind(run_id):
    with Session() as db:
        inspection = require(db, run_id)
        reviewed = {finding.sample_id for finding in _findings(db, run_id)}
        return {"run_id": run_id, "quota": inspection.quota, **blind_sheet(inspection.plan, reviewed)}


def detail(run_id):
    """交卷前只给设计概况；抽中样件全部回填后才公开分组与抽中概率。"""
    with Session() as db:
        inspection = require(db, run_id)
        complete = len(_findings(db, run_id)) == len(inspection.plan["items"])
        return inspection_view(inspection, include_plan=complete)


def findings(run_id):
    with Session() as db:
        require(db, run_id)
        return [finding_view(finding) for finding in _findings(db, run_id)]


def record_finding(run_id, body, actor):
    """回填一条盲检结论；同一件晚到记录覆盖旧结论。"""
    with Session.begin() as db:
        inspection = require(db, run_id)
        samples = {item["sample_id"] for item in inspection.plan["items"]}
        if body.sample_id not in samples:
            raise HTTPException(422, "复核结论不属于这次抽中的样件。")
        finding = db.scalar(select(Finding).where(Finding.run_id == run_id, Finding.sample_id == body.sample_id))
        created = finding is None
        if created:
            finding = Finding(run_id=run_id, sample_id=body.sample_id, recorder=actor)
            db.add(finding)
        finding.verdict = body.verdict.value
        finding.note = body.note
        finding.recorder = actor
        record(db, actor, "finding_recorded" if created else "finding_revised", run_id)
        db.flush()
        return finding_view(finding)


def summary(run_id):
    with Session() as db:
        inspection = require(db, run_id)
        return {
            "run_id": run_id, "quota": inspection.quota,
            **estimate(inspection.plan, _verdicts(db, run_id)),
            "findings": [finding_view(finding) for finding in _findings(db, run_id)],
        }
