from __future__ import annotations

import csv
from datetime import date, timedelta
from typing import Optional

from fastapi import APIRouter, Query

from ..services.csv_loader import _DATASETS_DIR
from ..services.employee_events import load_events_for_range

router = APIRouter()

SOURCE_COLORS = {
    "jira": "#FA7343",
    "gitlab": "#6B4FBB",
    "outlook": "#0078D4",
}


def _month_bounds(month: str) -> tuple[date, date]:
    """Premier et dernier jour d'un mois 'YYYY-MM'."""
    year, mo = int(month[:4]), int(month[5:7])
    start = date(year, mo, 1)
    end = (date(year + 1, 1, 1) if mo == 12 else date(year, mo + 1, 1)) - timedelta(days=1)
    return start, end


def _to_iso(stamp: str) -> str:
    """'YYYY-MM-DD HH:MM' -> 'YYYY-MM-DDTHH:MM:00'."""
    s = (stamp or "").strip()
    return s.replace(" ", "T") + ":00" if len(s) == 16 else s


# Endpoint GET /calendar/ - construit le calendrier mensuel d'activités d'un employé
# (Jira/GitLab/Outlook) agrégées par jour, avec un résumé par source. Fait appel à
# services/employee_events.load_events_for_range ; alimente la vue calendrier du frontend.
@router.get("/", summary="Activités d'un membre pour un mois donné")
def get_calendar(
    member: str = Query(description="Username employé (ex: badreddine.zitouni)"),
    month: str = Query(description="Mois au format YYYY-MM (ex: 2026-04)"),
    source: Optional[str] = Query(default=None, description="Filtrer par source: jira | gitlab | outlook"),
) -> dict:
    """Lit les traces depuis les CSV alimentés par la synchronisation GitLab/Jira/
    Outlook — la même source que le modèle ML, le chatbot et les tableaux de bord.

    Auparavant cet endpoint interrogeait la table Activity, alimentée par un second
    pipeline d'ingestion parallèle : les deux chemins appelaient les mêmes API et
    l'application utilisait deux identités distinctes pour la même personne.
    """
    start, end = _month_bounds(month)
    username = member.strip().lower()

    raw = load_events_for_range(username, start, end)
    if source:
        wanted = source.lower()
        raw = [e for e in raw if (e.get("source") or "").lower() == wanted]

    events = []
    by_source: dict[str, int] = {}
    for i, e in enumerate(raw):
        src = e.get("source") or "unknown"
        by_source[src] = by_source.get(src, 0) + 1
        duration = int(e.get("duration_minutes") or 0)
        start_iso = _to_iso(e.get("start", ""))
        try:
            from datetime import datetime
            end_iso = (datetime.fromisoformat(start_iso) + timedelta(minutes=duration)).isoformat()
        except ValueError:
            end_iso = start_iso
        events.append({
            "id": i + 1,
            "title": e.get("title") or e.get("activity_type") or "activité",
            "activity_type": e.get("activity_type") or "activité",
            "source": src,
            "color": SOURCE_COLORS.get(src, "#888888"),
            "start": start_iso,
            "end": end_iso,
            "duration_minutes": duration,
            "project": e.get("project") or None,
        })

    events.sort(key=lambda x: x["start"])

    by_day: dict[str, list] = {}
    for e in events:
        by_day.setdefault(e["start"][:10], []).append(e)

    return {
        "member": member,
        "month": month,
        "events": events,
        "by_day": by_day,
        "summary": {"total": len(events), "by_source": by_source},
    }


# Endpoint GET /calendar/members - liste les employés disponibles pour le sélecteur du
# calendrier, lue directement depuis datasets/employees.csv (services/csv_loader).
@router.get("/members", summary="Employés disponibles")
def get_members() -> dict:
    """Liste issue de datasets/employees.csv — même référentiel que /ai/employees,
    afin que les deux sélecteurs du tableau de bord désignent les mêmes personnes.
    """
    path = _DATASETS_DIR / "employees.csv"
    members = []
    if path.exists():
        with path.open(newline="", encoding="utf-8") as fh:
            for row in csv.DictReader(fh):
                username = (row.get("username") or "").strip()
                if not username:
                    continue
                full = f"{row.get('first','')} {row.get('last','')}".strip()
                members.append({
                    "id": username,                       # l'identité EST le username
                    "label": full or username,
                    "username": username,
                    "team": row.get("team", ""),
                })
    members.sort(key=lambda m: m["label"].lower())
    return {"members": members}
