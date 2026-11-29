from __future__ import annotations

import csv
import os
from pathlib import Path
from typing import Any

from .csv_loader import _DATASETS_DIR, get_gitlab, get_jira, get_outlook
from .gitlab_client import GitLabClient, load_gitlab_config
from .jira_client import JiraClient, load_jira_config
from .outlook_client import OutlookClient, load_outlook_config

GITLAB_CSV = _DATASETS_DIR / "gitlab_enterprise.csv"
JIRA_CSV = _DATASETS_DIR / "jira_enterprise.csv"
OUTLOOK_CSV = _DATASETS_DIR / "outlook_enterprise.csv"
EMPLOYEES_CSV = _DATASETS_DIR / "employees.csv"

GITLAB_CSV_COLUMNS = ["commit_id", "author_name", "author_email", "created_at", "title", "project_ref", "web_url"]
JIRA_CSV_COLUMNS = [
    "key", "title", "type", "status", "priority", "labels", "assignee",
    "created_date", "started_date", "completed_date", "total_duration", "active_duration",
    "source", "project",
]
OUTLOOK_CSV_COLUMNS = [
    "subject", "organizer", "attendees", "start_datetime", "end_datetime",
    "duration_minutes", "meeting_type", "location", "team",
]
EMPLOYEES_CSV_COLUMNS = ["username", "first", "last", "team", "is_lead"]

_MEETING_TYPE_KEYWORDS = [
    ("standup",      "Standup"),
    ("daily",        "Standup"),
    ("retro",        "Retrospective"),
    ("planning",     "Planning"),
    ("grooming",     "Grooming"),
    ("review",       "Review"),
    ("sync",         "Sync"),
    ("1:1",          "1:1"),
    ("one on one",   "1:1"),
    ("validation",   "Review"),
]


# Devine le type de reunion (Standup, Retro, ...) a partir de mots-cles dans le sujet.
def _infer_meeting_type(subject: str) -> str:
    s = (subject or "").lower()
    for keyword, label in _MEETING_TYPE_KEYWORDS:
        if keyword in s:
            return label
    return "Meeting"

# Real (non-synthetic) contributors are tagged with this team so they're
# easy to spot/filter in the dashboard, distinct from the synthetic teams.
REAL_DATA_TEAM = "pfe-real"


# Lit un CSV existant et retourne l'ensemble des valeurs d'une colonne,
# utilise pour deduper les nouvelles lignes avant insertion.
def _existing_values(path: Path, column: str) -> set[str]:
    if not path.exists():
        return set()
    with path.open(newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        return {row[column] for row in reader if row.get(column)}


# Ajoute des lignes a la fin d'un CSV, en ecrivant l'en-tete si le fichier n'existe pas encore.
def _append_rows(path: Path, columns: list[str], rows: list[dict[str, Any]]) -> None:
    if not rows:
        return
    file_exists = path.exists()
    with path.open("a", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=columns)
        if not file_exists:
            writer.writeheader()
        for row in rows:
            writer.writerow(row)


def _load_identity_aliases() -> dict[str, str]:
    """The same real person can have different emails across GitLab/Jira/Outlook
    (e.g. a school email for GitLab, a personal one for Jira). Without this,
    they'd show up as two different "employees" and their activity would be
    split instead of aggregated. IDENTITY_ALIASES in .env maps every known
    email to one canonical username: "email1:username,email2:username"."""
    raw = os.getenv("IDENTITY_ALIASES", "")
    aliases: dict[str, str] = {}
    for pair in raw.split(","):
        pair = pair.strip()
        if not pair or ":" not in pair:
            continue
        email, username = pair.split(":", 1)
        aliases[email.strip().lower()] = username.strip().lower()
    return aliases


# Convertit un email en username canonique, via les alias IDENTITY_ALIASES
# ou a defaut la partie locale de l'email (ou le nom si pas d'email).
def _resolve_username(email: str, fallback_name: str = "") -> str:
    email = (email or "").strip().lower()
    aliases = _load_identity_aliases()
    if email in aliases:
        return aliases[email]
    if email:
        return email.split("@")[0]
    # No email at all (e.g. a Jira account with a privacy-restricted email) —
    # fall back to a sanitized version of the display name.
    return "".join(fallback_name.split()).lower()


# Alias simplifie de _resolve_username sans nom de secours (cas GitLab).
def _username_from_email(email: str) -> str:
    return _resolve_username(email)


# Recupere tous les commits GitLab via l'API et les ajoute a gitlab_enterprise.csv.
# Appele par ingest_runner.run_full_ingest() (routeur routers/traces.py) et par le scheduler.
def sync_gitlab_to_csv() -> dict[str, Any]:
    """Fetch every commit on the configured GitLab project and append the new
    ones (deduped by commit_id) into gitlab_enterprise.csv — the same file
    the ML workload model, ARIA chatbot and team dashboards read via
    csv_loader. Also registers any new commit author into employees.csv so
    they show up in employee pickers/team views.
    """
    cfg = load_gitlab_config()
    if not cfg.token or not cfg.default_project:
        return {"error": "GitLab not configured", "inserted_commits": 0, "inserted_employees": 0}

    client = GitLabClient(cfg)
    commits = client.list_all_commits(cfg.default_project)

    known_ids = _existing_values(GITLAB_CSV, "commit_id")
    known_users = _existing_values(EMPLOYEES_CSV, "username")

    new_commit_rows: list[dict[str, Any]] = []
    new_employee_rows: list[dict[str, Any]] = []

    for c in commits:
        commit_id = c.get("id") or c.get("short_id")
        if not commit_id or commit_id in known_ids:
            continue
        known_ids.add(commit_id)

        author_email = c.get("author_email") or ""
        author_name = c.get("author_name") or author_email or "unknown"

        new_commit_rows.append({
            "commit_id":    commit_id,
            "author_name":  author_name,
            "author_email": author_email,
            "created_at":   c.get("created_at") or "",
            "title":        c.get("title") or c.get("message") or "",
            "project_ref":  cfg.default_project,
            "web_url":      c.get("web_url") or "",
        })

        username = _username_from_email(author_email)
        if username and username not in known_users:
            known_users.add(username)
            name_parts = author_name.strip().split()
            first = name_parts[0] if name_parts else username
            last = " ".join(name_parts[1:]) if len(name_parts) > 1 else ""
            new_employee_rows.append({
                "username": username,
                "first":    first,
                "last":     last,
                "team":     REAL_DATA_TEAM,
                "is_lead":  "False",
            })

    _append_rows(GITLAB_CSV, GITLAB_CSV_COLUMNS, new_commit_rows)
    _append_rows(EMPLOYEES_CSV, EMPLOYEES_CSV_COLUMNS, new_employee_rows)

    if new_commit_rows:
        get_gitlab.cache_clear()

    return {
        "source":             "gitlab_csv",
        "project":            cfg.default_project,
        "fetched":            len(commits),
        "inserted_commits":   len(new_commit_rows),
        "inserted_employees": len(new_employee_rows),
    }


# Tronque un timestamp ISO a sa partie date (YYYY-MM-DD).
def _date_only(iso_ts: str) -> str:
    return (iso_ts or "")[:10]


# Recupere tous les tickets Jira via l'API et synchronise jira_enterprise.csv.
# Appele par ingest_runner.run_full_ingest() (routeur routers/traces.py) et par le scheduler.
def sync_jira_to_csv() -> dict[str, Any]:
    """Fetch every issue on the configured Jira project and append the new
    ones (deduped by issue key) into jira_enterprise.csv. Existing issues
    whose status/dates changed since the last sync are refreshed in place —
    unlike commits, tickets keep changing after they're first seen. Also
    registers any new assignee into employees.csv.
    """
    cfg = load_jira_config()
    if not cfg.base_url or not cfg.email or not cfg.api_token:
        return {"error": "Jira not configured", "inserted_issues": 0, "updated_issues": 0, "inserted_employees": 0}

    client = JiraClient(cfg)
    snapshots = client.get_issue_snapshots()

    existing_rows: list[dict[str, Any]] = []
    if JIRA_CSV.exists():
        with JIRA_CSV.open(newline="", encoding="utf-8") as fh:
            existing_rows = list(csv.DictReader(fh))
    existing_by_key = {row["key"]: row for row in existing_rows if row.get("key")}
    known_users = _existing_values(EMPLOYEES_CSV, "username")

    inserted = 0
    updated = 0
    new_employee_rows: list[dict[str, Any]] = []

    for snap in snapshots:
        key = snap["key"]
        assignee_username = _resolve_username(snap["assignee_email"], snap["assignee_name"])

        row = {
            "key":             key,
            "title":           snap["title"],
            "type":            snap["type"],
            "status":          snap["status"],
            "priority":        snap["priority"],
            "labels":          snap["labels"],
            "assignee":        assignee_username,
            "created_date":    _date_only(snap["created_date"]),
            "started_date":    _date_only(snap["started_date"]),
            "completed_date":  _date_only(snap["completed_date"]),
            "total_duration":  "",
            "active_duration": "",
            "source":          "jira",
            "project":         snap["project"],
        }

        if key not in existing_by_key:
            existing_by_key[key] = row
            inserted += 1
        elif existing_by_key[key] != row:
            existing_by_key[key] = row
            updated += 1

        if assignee_username and assignee_username not in known_users:
            known_users.add(assignee_username)
            name_parts = (snap["assignee_name"] or assignee_username).strip().split()
            first = name_parts[0] if name_parts else assignee_username
            last = " ".join(name_parts[1:]) if len(name_parts) > 1 else ""
            new_employee_rows.append({
                "username": assignee_username,
                "first":    first,
                "last":     last,
                "team":     REAL_DATA_TEAM,
                "is_lead":  "False",
            })

    if inserted or updated:
        with JIRA_CSV.open("w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=JIRA_CSV_COLUMNS)
            writer.writeheader()
            for row in existing_by_key.values():
                writer.writerow(row)
        get_jira.cache_clear()

    _append_rows(EMPLOYEES_CSV, EMPLOYEES_CSV_COLUMNS, new_employee_rows)

    return {
        "source":             "jira_csv",
        "project":            cfg.project_key,
        "fetched":            len(snapshots),
        "inserted_issues":    inserted,
        "updated_issues":     updated,
        "inserted_employees": len(new_employee_rows),
    }


# Reformate une date renvoyee par Microsoft Graph vers le format du CSV Outlook.
def _fmt_dt(graph_dt: str) -> str:
    """Graph returns 'YYYY-MM-DDTHH:MM:SS.fffffff' — reformat to the
    'YYYY-MM-DD HH:MM' shape the synthetic dataset already uses."""
    s = (graph_dt or "")
    if len(s) < 16:
        return ""
    return s[:16].replace("T", " ")


# Parse une date Microsoft Graph (fraction de seconde variable) en datetime Python.
def _parse_graph_dt(graph_dt: str):
    from datetime import datetime
    s = (graph_dt or "").strip()
    if not s:
        return None
    if "." in s:
        base, frac = s.split(".", 1)
        s = f"{base}.{(frac + '000000')[:6]}"
    try:
        return datetime.fromisoformat(s)
    except ValueError:
        return None


# Recupere les evenements du calendrier Outlook via Microsoft Graph et
# synchronise outlook_enterprise.csv. Appele par ingest_runner.run_full_ingest()
# (routeur routers/traces.py) et par le scheduler.
def sync_outlook_to_csv() -> dict[str, Any]:
    """Fetch calendar events for the configured Outlook mailbox and append
    the new ones (deduped by subject+start+organizer) into
    outlook_enterprise.csv. Also registers the organizer and any attendees
    into employees.csv so they show up as real team members.
    """
    cfg = load_outlook_config()
    app_only_ready = bool(cfg.tenant_id and cfg.client_id and cfg.client_secret and cfg.user_id)
    if not app_only_ready and not cfg.access_token:
        return {"error": "Outlook not configured", "inserted_events": 0, "inserted_employees": 0}

    client = OutlookClient(cfg)
    try:
        events = client.get_calendar_events_raw()
    except Exception as exc:
        return {"error": str(exc), "inserted_events": 0, "inserted_employees": 0}

    existing_rows: list[dict[str, Any]] = []
    if OUTLOOK_CSV.exists():
        with OUTLOOK_CSV.open(newline="", encoding="utf-8") as fh:
            existing_rows = list(csv.DictReader(fh))
    known_keys = {
        (r.get("subject", ""), r.get("start_datetime", ""), r.get("organizer", ""))
        for r in existing_rows
    }
    known_users = _existing_values(EMPLOYEES_CSV, "username")

    employee_team: dict[str, str] = {}
    if EMPLOYEES_CSV.exists():
        with EMPLOYEES_CSV.open(newline="", encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                if r.get("username"):
                    employee_team[r["username"]] = r.get("team", REAL_DATA_TEAM)

    new_event_rows: list[dict[str, Any]] = []
    new_employee_rows: list[dict[str, Any]] = []

    # Enregistre un organisateur/participant inconnu dans la liste des nouveaux employes.
    def _register(username: str, display_name: str) -> None:
        if username and username not in known_users:
            known_users.add(username)
            name_parts = (display_name or username).strip().split()
            first = name_parts[0] if name_parts else username
            last = " ".join(name_parts[1:]) if len(name_parts) > 1 else ""
            new_employee_rows.append({
                "username": username, "first": first, "last": last,
                "team": REAL_DATA_TEAM, "is_lead": "False",
            })

    for e in events:
        start_fmt = _fmt_dt(e["start"])
        organizer_username = _resolve_username(e["organizer_email"], e["organizer_name"])
        dedup_key = (e["subject"], start_fmt, organizer_username)
        if dedup_key in known_keys:
            continue
        known_keys.add(dedup_key)

        attendee_usernames = [_resolve_username(email) for email in e["attendee_emails"]]
        attendee_usernames = [u for u in attendee_usernames if u and u != organizer_username]

        start_dt = _parse_graph_dt(e["start"])
        end_dt = _parse_graph_dt(e["end"])
        duration_min = int((end_dt - start_dt).total_seconds() // 60) if start_dt and end_dt else 0

        new_event_rows.append({
            "subject":          e["subject"],
            "organizer":        organizer_username,
            "attendees":        ";".join(attendee_usernames),
            "start_datetime":   start_fmt,
            "end_datetime":     _fmt_dt(e["end"]),
            "duration_minutes": duration_min,
            "meeting_type":     _infer_meeting_type(e["subject"]),
            "location":         e["location"],
            "team":             employee_team.get(organizer_username, REAL_DATA_TEAM),
        })

        _register(organizer_username, e["organizer_name"])
        for uname in attendee_usernames:
            _register(uname, uname)

    _append_rows(OUTLOOK_CSV, OUTLOOK_CSV_COLUMNS, new_event_rows)
    _append_rows(EMPLOYEES_CSV, EMPLOYEES_CSV_COLUMNS, new_employee_rows)

    if new_event_rows:
        get_outlook.cache_clear()

    return {
        "source":             "outlook_csv",
        "fetched":            len(events),
        "inserted_events":    len(new_event_rows),
        "inserted_employees": len(new_employee_rows),
    }


# Appele par ingest_runner.run_full_ingest() a la fin de chaque cycle de synchro.
def sync_employees_to_db() -> dict[str, Any]:
    """Miroir de employees.csv (source de verite) vers les tables employees/teams.

    Permet a manual_tasks et day_comments d'avoir une vraie cle etrangere vers un
    employe reel, au lieu d'une simple chaine libre. Appele au demarrage et a la
    fin de chaque cycle de synchro (voir ingest_runner.run_full_ingest), pour que
    tout nouvel employe decouvert via GitLab/Jira/Outlook soit immediatement
    referencable depuis l'UI (creation de tache, ajout d'une note manager).
    """
    from sqlalchemy import select

    from ..db import SessionLocal
    from ..models import Employee, Team

    if not EMPLOYEES_CSV.exists():
        return {"synced_employees": 0, "synced_teams": 0}

    with EMPLOYEES_CSV.open(newline="", encoding="utf-8") as fh:
        rows = [r for r in csv.DictReader(fh) if (r.get("username") or "").strip()]

    team_names = sorted({(row.get("team") or "").strip() for row in rows if row.get("team")})

    with SessionLocal() as db:
        teams_by_name = {t.name: t for t in db.scalars(select(Team)).all()}
        for name in team_names:
            if name not in teams_by_name:
                db.add(Team(name=name))
        db.commit()

        teams_by_name = {t.name: t for t in db.scalars(select(Team)).all()}
        employees_by_username = {e.username: e for e in db.scalars(select(Employee)).all()}

        for row in rows:
            username = row["username"].strip()
            team = teams_by_name.get((row.get("team") or "").strip())
            emp = employees_by_username.get(username)
            if emp is None:
                emp = Employee(username=username)
                db.add(emp)
            emp.first_name = (row.get("first") or "").strip() or None
            emp.last_name = (row.get("last") or "").strip() or None
            emp.team_id = team.id if team else None
            emp.is_lead = (row.get("is_lead") or "").strip() == "True"
        db.commit()

    return {"synced_employees": len(rows), "synced_teams": len(team_names)}