import json

import pytest
from fastapi.testclient import TestClient

import src.main as main
from src.business.algorithm import analyze
from src.business.demo import demo_rows
from src.business.inspection import LOOSEN, TIGHTEN
from src.config.settings import Session
from src.models.dataset import Dataset
from src.models.run import Run
from src.services.datasets import save_in
from src.utils.csv_data import digest

PASSWORD = "Yangfan-demo-2026"


@pytest.fixture(scope="module")
def client():
    with TestClient(main.app) as test_client:
        yield test_client


def token(client, email):
    response = client.post("/api/auth/login", json={"email": email, "password": PASSWORD})
    assert response.status_code == 200, response.text
    return {"Authorization": "Bearer " + response.json()["token"]}


@pytest.fixture(scope="module")
def approver(client):
    return token(client, "reviewer@demo.local")


@pytest.fixture(scope="module")
def operator(client):
    return token(client, "analyst@demo.local")


def make_run():
    rows = demo_rows()
    result = analyze(rows, 0.55)
    with Session.begin() as db:
        dataset, _ = save_in(db, "抽检测试", rows, "seed", audit=False)
        run = Run(
            dataset_id=dataset.id, label="抽检测试", parameter=0.55, actor="seed",
            status="succeeded", result=result,
        )
        db.add(run)
        db.flush()
        return run.id, result


def approve(client, headers, run_id, result):
    approved = [row["sample_id"] for row in result["rows"] if row["decision"] in (LOOSEN, TIGHTEN)]
    response = client.post(
        f"/api/runs/{run_id}/review", headers=headers,
        json={"decision": "approve", "samples": approved, "note": "签发交接"},
    )
    assert response.status_code == 201, response.text


def plan_of(run_id):
    from src.services import inspections

    with Session() as db:
        return inspections.require(db, run_id).plan


def test_creation_is_idempotent_and_quota_locked(client, operator, approver):
    run_id, result = make_run()
    approve(client, approver, run_id, result)

    first = client.post(f"/api/domain/cross-checks/{run_id}", headers=operator, json={"quota": 2})
    assert first.status_code == 200, first.text
    assert first.json()["created"] is True

    again = client.post(f"/api/domain/cross-checks/{run_id}", headers=operator, json={"quota": 2})
    assert again.status_code == 200
    assert again.json()["created"] is False
    assert again.json()["id"] == first.json()["id"]

    changed = client.post(f"/api/domain/cross-checks/{run_id}", headers=operator, json={"quota": 3})
    assert changed.status_code == 409


def test_requires_signed_handoff(client, operator):
    run_id, _ = make_run()
    response = client.post(f"/api/domain/cross-checks/{run_id}", headers=operator, json={"quota": 1})
    assert response.status_code == 409
    assert "签发" in response.json()["detail"]


def test_blind_sheet_hides_bench_and_stratum(client, operator, approver):
    run_id, result = make_run()
    approve(client, approver, run_id, result)
    client.post(f"/api/domain/cross-checks/{run_id}", headers=operator, json={"quota": 2})

    sheet = client.get(f"/api/domain/cross-checks/{run_id}/samples", headers=approver).json()
    blob = json.dumps(sheet, ensure_ascii=False)
    for secret in (LOOSEN, TIGHTEN, "票占比", "stratum", "pi", "prediction"):
        assert secret not in blob
    assert all(set(item) == {"sample_id", "figure"} for item in sheet["items"])
    assert len(sheet["items"]) == len(plan_of(run_id)["items"])


def test_estimate_requires_reviewer_findings_and_tightens(client, operator, approver):
    run_id, result = make_run()
    approve(client, approver, run_id, result)
    client.post(f"/api/domain/cross-checks/{run_id}", headers=operator, json={"quota": 4})
    plan = plan_of(run_id)
    items = plan["items"]

    empty = client.get(f"/api/domain/cross-checks/{run_id}/estimate", headers=operator).json()
    assert empty["overall"]["complete"] is False
    assert empty["overall"]["misassignment_pct"] is None
    assert empty["overall"]["upper_pct"] == 100.0

    # 分析师不能回填
    first = items[0]
    denied = client.post(
        f"/api/domain/cross-checks/{run_id}/findings", headers=operator,
        json={"sample_id": first["sample_id"], "verdict": first["prediction"]},
    )
    assert denied.status_code == 403

    # 非抽样件被拒
    outside = next(row["sample_id"] for row in result["rows"]
                   if row["sample_id"] not in {item["sample_id"] for item in items})
    rejected = client.post(
        f"/api/domain/cross-checks/{run_id}/findings", headers=approver,
        json={"sample_id": outside, "verdict": LOOSEN},
    )
    assert rejected.status_code == 422

    # 先回填除最后一件外的正向结论
    for item in items[:-1]:
        client.post(
            f"/api/domain/cross-checks/{run_id}/findings", headers=approver,
            json={"sample_id": item["sample_id"], "verdict": item["prediction"]},
        )
    partial = client.get(f"/api/domain/cross-checks/{run_id}/estimate", headers=operator).json()
    assert partial["overall"]["complete"] is False
    assert partial["overall"]["lower_pct"] <= partial["overall"]["upper_pct"]

    # 晚到记录补全，并故意给一件改派 → 点估计非零
    last = items[-1]
    wrong = LOOSEN if last["prediction"] != LOOSEN else TIGHTEN
    client.post(
        f"/api/domain/cross-checks/{run_id}/findings", headers=approver,
        json={"sample_id": last["sample_id"], "verdict": wrong},
    )
    full = client.get(f"/api/domain/cross-checks/{run_id}/estimate", headers=operator).json()
    assert full["overall"]["complete"] is True
    assert full["overall"]["lower_pct"] == full["overall"]["upper_pct"] == full["overall"]["misassignment_pct"]
    assert full["overall"]["misassignment_pct"] > 0

    # 同一件的晚到更正覆盖旧结论，范围随之变化
    client.post(
        f"/api/domain/cross-checks/{run_id}/findings", headers=approver,
        json={"sample_id": last["sample_id"], "verdict": last["prediction"], "note": "复测更正"},
    )
    corrected = client.get(f"/api/domain/cross-checks/{run_id}/estimate", headers=operator).json()
    assert corrected["overall"]["misassignment_pct"] == 0.0

    detail = client.get(f"/api/domain/cross-checks/{run_id}", headers=operator).json()
    assert "plan" in detail


def test_detail_hides_plan_until_all_reviewed(client, operator, approver):
    run_id, result = make_run()
    approve(client, approver, run_id, result)
    client.post(f"/api/domain/cross-checks/{run_id}", headers=operator, json={"quota": 2})
    detail = client.get(f"/api/domain/cross-checks/{run_id}", headers=operator).json()
    assert "plan" not in detail
    assert detail["planned"] == len(plan_of(run_id)["items"])
