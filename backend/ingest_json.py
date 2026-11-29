"""
Ingest the 3 JSON trace files (Jira, GitLab, Outlook) into PostgreSQL.

Usage (from the backend/ directory):
    .\.venv_run\Scripts\python.exe ingest_json.py
"""
from __future__ import annotations

import hashlib
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

# Make sure app package is importable
sys.path.insert(0, str(Path(__file__).parent))

from dotenv import load_dotenv
load_dotenv(dotenv_path=Path(__file__).parents[1] / ".env")

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.db import SessionLocal, engine
from app.models import Base, Activity, ActivitySource, Project, Resource

# ── JSON file paths ────────────────────────────────────────────────────────────
BACKEND_DIR = Path(__file__).parent
JIRA_FILE   = BACKEND_DIR / "jira_detailed_traces.json"
GITLAB_FILE = BACKEND_DIR / "gitlab_detailed_traces.json"
OUTLOOK_FILE = BACKEND_DIR / "outlook_detailed_traces.json"


def sha256_hex(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()


def parse_dt(raw: str | None) -> datetime | None:
    if not raw:
        return None
    import re
    raw = raw.strip()
    # Normalize +0100 -> +01:00 (Jira format)
    raw = re.sub(r'([+-])(\d{2})(\d{2})$', r'\1\2:\3', raw)
    # Truncate fractional seconds beyond 6 digits: .0000000 -> .000000
    raw = re.sub(r'(\.\d{6})\d+', r'\1', raw)
    raw = raw.replace("Z", "+00:00")
    try:
        dt = datetime.fromisoformat(raw)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


# ── helpers ────────────────────────────────────────────────────────────────────

def get_or_create_source(db, name: str) -> ActivitySource:
    obj = db.scalar(select(ActivitySource).where(ActivitySource.name == name))
    if not obj:
        obj = ActivitySource(name=name)
        db.add(obj)
        db.flush()
    return obj


def get_or_create_resource(db, label: str) -> Resource:
    key = sha256_hex(label.strip().lower())
    obj = db.scalar(select(Resource).where(Resource.resource_key == key))
    if not obj:
        obj = Resource(resource_key=key, label=label)
        db.add(obj)
        db.flush()
    return obj


def get_or_create_project(db, project_ref: str) -> Project:
    obj = db.scalar(select(Project).where(Project.project_ref == project_ref))
    if not obj:
        obj = Project(project_ref=project_ref)
        db.add(obj)
        db.flush()
    return obj


def already_exists(db, source_id: int, activity_type: str, external_ref: str) -> bool:
    return db.scalar(
        select(Activity).where(
            Activity.source_id == source_id,
            Activity.activity_type == activity_type,
            Activity.external_ref == external_ref,
        )
    ) is not None


def insert_activity(db, *, source_id, resource_id, project_id,
                    activity_type, start_time, end_time, duration_seconds,
                    external_ref, title) -> bool:
    if already_exists(db, source_id, activity_type, external_ref):
        return False
    act = Activity(
        source_id=source_id,
        resource_id=resource_id,
        project_id=project_id,
        activity_type=activity_type,
        start_time=start_time,
        end_time=end_time,
        duration_seconds=duration_seconds,
        external_ref=external_ref,
        title=title,
    )
    db.add(act)
    try:
        db.flush()
        return True
    except IntegrityError:
        db.rollback()
        return False


# ── per-source ingestors ───────────────────────────────────────────────────────

def ingest_jira(db) -> tuple[int, int]:
    if not JIRA_FILE.exists():
        print(f"  [SKIP] {JIRA_FILE} not found")
        return 0, 0

    data = json.loads(JIRA_FILE.read_text(encoding="utf-8"))
    traces = data.get("jira_traces", [])
    source = get_or_create_source(db, "jira")
    inserted = skipped = 0

    for t in traces:
        member  = t.get("member_name") or "unknown"
        action  = t.get("action_type") or "unknown"
        issue_id = t.get("issue_id") or "unknown"
        summary = t.get("issue_summary")
        ts_raw  = t.get("timestamp")
        details = t.get("details") or ""

        start = parse_dt(ts_raw)
        if not start:
            skipped += 1
            continue

        end = start + timedelta(minutes=15)
        duration = 15 * 60

        # project from issue key prefix e.g. "KAN-8" -> "KAN"
        project_ref = issue_id.split("-")[0] if "-" in issue_id else issue_id
        resource = get_or_create_resource(db, member)
        project  = get_or_create_project(db, project_ref)

        # external_ref must be unique per (source, activity_type)
        external_ref = f"{issue_id}|{ts_raw}"[:128]

        ok = insert_activity(
            db,
            source_id=source.id,
            resource_id=resource.id,
            project_id=project.id,
            activity_type=action,
            start_time=start,
            end_time=end,
            duration_seconds=duration,
            external_ref=external_ref,
            title=summary or details[:200],
        )
        if ok:
            inserted += 1
        else:
            skipped += 1

    return inserted, skipped


def ingest_gitlab(db) -> tuple[int, int]:
    if not GITLAB_FILE.exists():
        print(f"  [SKIP] {GITLAB_FILE} not found")
        return 0, 0

    data = json.loads(GITLAB_FILE.read_text(encoding="utf-8"))
    traces = data.get("gitlab_traces", [])
    if not traces:
        print("  [INFO] gitlab_detailed_traces.json has 0 commits — nothing to ingest")
        return 0, 0

    source = get_or_create_source(db, "gitlab")
    commit_duration = 30 * 60  # 30 min per commit
    inserted = skipped = 0

    for t in traces:
        commit_id = t.get("commit_id") or t.get("issue_id")
        if not commit_id:
            skipped += 1
            continue

        member  = t.get("member_name") or t.get("committer_name") or "unknown"
        ts_raw  = t.get("timestamp")
        message = t.get("issue_summary") or t.get("commit_message") or ""
        repo    = t.get("details", "").split("|")[0].strip() or "unknown-repo"

        start = parse_dt(ts_raw)
        if not start:
            skipped += 1
            continue

        end = start + timedelta(seconds=commit_duration)
        resource = get_or_create_resource(db, member)
        project  = get_or_create_project(db, repo)

        ok = insert_activity(
            db,
            source_id=source.id,
            resource_id=resource.id,
            project_id=project.id,
            activity_type="commit",
            start_time=start,
            end_time=end,
            duration_seconds=commit_duration,
            external_ref=str(commit_id)[:128],
            title=message[:500],
        )
        if ok:
            inserted += 1
        else:
            skipped += 1

    return inserted, skipped


def ingest_outlook(db) -> tuple[int, int]:
    if not OUTLOOK_FILE.exists():
        print(f"  [SKIP] {OUTLOOK_FILE} not found")
        return 0, 0

    data = json.loads(OUTLOOK_FILE.read_text(encoding="utf-8"))
    traces = data.get("outlook_traces", [])
    source = get_or_create_source(db, "outlook")
    inserted = skipped = 0

    for t in traces:
        member   = t.get("member_name") or "unknown"
        subject  = t.get("issue_summary") or t.get("details") or "Meeting"
        event_id = t.get("issue_id") or ""
        ts_raw   = t.get("timestamp")

        start = parse_dt(ts_raw)
        if not start:
            skipped += 1
            continue

        # Outlook traces don't carry end_time — default 1 hour
        end = start + timedelta(hours=1)
        duration = 3600

        resource = get_or_create_resource(db, member)

        ok = insert_activity(
            db,
            source_id=source.id,
            resource_id=resource.id,
            project_id=None,
            activity_type="Calendar Meeting",
            start_time=start,
            end_time=end,
            duration_seconds=duration,
            external_ref=event_id[:128] if event_id else f"outlook|{ts_raw}",
            title=subject[:500],
        )
        if ok:
            inserted += 1
        else:
            skipped += 1

    return inserted, skipped


# ── main ───────────────────────────────────────────────────────────────────────

def main() -> None:
    # Ensure tables exist
    Base.metadata.create_all(bind=engine)

    with SessionLocal() as db:
        print("Ingesting Jira traces...")
        ji, js = ingest_jira(db)
        print(f"  inserted={ji}  skipped={js}")

        print("Ingesting GitLab traces...")
        gi, gs = ingest_gitlab(db)
        print(f"  inserted={gi}  skipped={gs}")

        print("Ingesting Outlook traces...")
        oi, os_ = ingest_outlook(db)
        print(f"  inserted={oi}  skipped={os_}")

        db.commit()

    total = ji + gi + oi
    print(f"\nDone. Total inserted: {total}")


if __name__ == "__main__":
    main()
