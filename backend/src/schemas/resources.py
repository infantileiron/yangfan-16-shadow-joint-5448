from datetime import datetime, timezone


def utc(value: datetime | None):
    return value.replace(tzinfo=timezone.utc).isoformat() if value else None


def dataset_view(dataset, include_rows=False):
    item = {
        "id": dataset.id, "name": dataset.name, "count": len(dataset.rows),
        "checksum": dataset.checksum, "author": dataset.author, "created_at": utc(dataset.created_at),
    }
    if include_rows:
        item["rows"] = dataset.rows
    return item


def run_view(run, include_result=False):
    item = {
        "id": run.id, "dataset_id": run.dataset_id, "label": run.label, "parameter": run.parameter,
        "status": run.status, "error": run.error, "actor": run.actor,
        "created_at": utc(run.created_at), "started_at": utc(run.started_at),
        "finished_at": utc(run.finished_at),
    }
    if include_result:
        item["result"] = run.result
    return item


def review_view(review):
    return {
        "id": review.id, "run_id": review.run_id, "decision": review.decision,
        "samples": review.samples, "note": review.note, "reviewer": review.reviewer,
        "created_at": utc(review.created_at),
    }


def inspection_view(inspection, include_plan=False):
    item = {
        "id": inspection.id, "run_id": inspection.run_id, "quota": inspection.quota,
        "planned": len(inspection.plan["items"]),
        "author": inspection.author, "created_at": utc(inspection.created_at),
    }
    if include_plan:
        item["plan"] = inspection.plan
    return item


def finding_view(finding):
    return {
        "id": finding.id, "run_id": finding.run_id, "sample_id": finding.sample_id,
        "verdict": finding.verdict, "note": finding.note, "recorder": finding.recorder,
        "created_at": utc(finding.created_at), "updated_at": utc(finding.updated_at),
    }


def audit_view(event):
    return {"actor": event.actor, "action": event.action, "subject": event.subject, "created_at": utc(event.created_at)}
