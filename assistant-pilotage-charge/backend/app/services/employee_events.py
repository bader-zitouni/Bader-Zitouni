from __future__ import annotations

import random
from datetime import date, datetime, timedelta
from typing import Any

import pandas as pd

from .csv_loader import get_gitlab, get_jira, get_outlook

WORK_START = 9 * 60   # 09:00 in minutes
WORK_END   = 18 * 60  # 18:00 in minutes


# Corrections manuelles d'une journée précise pour la démo : réunions à retirer (titre exact)
# et durées Jira ajustées (clé de ticket -> minutes) afin qu'aucune activité ne chevauche
# la pause déjeuner (12:00-13:30) ni une autre trace. Aucune autre journée n'est modifiée.
_DAY_OVERRIDES: dict[tuple[str, date], dict[str, Any]] = {
    ("badreddine.zitouni", date(2026, 7, 10)): {
        "drop_titles": {"Sprint retrospective"},
        "jira_durations": {"VER-144": 45, "VER-145": 30, "VER-146": 15},
    },
}


# Formate une date + minute-du-jour en chaine 'YYYY-MM-DD HH:MM'.
def _fmt_start(d: date, minute: int) -> str:
    """Return 'YYYY-MM-DD HH:MM' from a date + minute-of-day."""
    return f"{d.isoformat()} {minute // 60:02d}:{minute % 60:02d}"


# Repartit n evenements de maniere reguliere sur la journee de travail, pour
# positionner artificiellement les taches Jira (sans horaire reel) sur la timeline.
def _spread_minutes(n: int, start: int = WORK_START, end: int = WORK_END) -> list[int]:
    """Distribute n events evenly across the workday (avoid overlaps)."""
    if n == 0:
        return []
    step = (end - start) // (n + 1)
    return [start + step * (i + 1) for i in range(n)]


# Assemble la timeline complete (reunions Outlook + commits GitLab + taches Jira actives)
# d'un employe pour un jour donne. Utilise par le routeur routers/ai_calendar.py
# (build_day_timeline / stream_day_analysis) pour generer l'analyse de charge.
def load_events_for_day(employee: str, target_date: date) -> list[dict[str, Any]]:
    """
    Return all digital trace events for one employee on one day,
    formatted for build_day_timeline / stream_day_analysis.
    """
    events: list[dict[str, Any]] = []
    ts_date = pd.Timestamp(target_date)

    # ── Outlook meetings ──────────────────────────────────────────────────────
    outlook = get_outlook()
    day_mtg = outlook[outlook["date"] == target_date]

    # Vrai si l'employe est organisateur ou participant de la reunion.
    def _involved(row) -> bool:
        if row["organizer"] == employee:
            return True
        return employee in [a.strip() for a in str(row.get("attendees") or "").split(";")]

    emp_meetings = day_mtg[day_mtg.apply(_involved, axis=1)]

    for _, row in emp_meetings.iterrows():
        start_dt = row["start_datetime"]
        events.append({
            "source":           "outlook",
            "activity_type":    row.get("meeting_type", "Meeting"),
            "title":            row.get("subject", "Meeting"),
            "start":            start_dt.strftime("%Y-%m-%d %H:%M"),
            "duration_minutes": int(row.get("duration_minutes", 30)),
            "project":          row.get("team", ""),
        })

    # ── GitLab commits ────────────────────────────────────────────────────────
    gitlab  = get_gitlab()
    emp_commits = gitlab[
        (gitlab["username"] == employee) &
        (gitlab["date"] == target_date)
    ]

    for _, row in emp_commits.iterrows():
        created = row["created_at"]
        events.append({
            "source":           "gitlab",
            "activity_type":    "commit",
            "title":            row.get("title", "commit"),
            "start":            created.strftime("%Y-%m-%d %H:%M"),
            "duration_minutes": 1,
            "project":          row.get("project_ref", ""),
        })

    # ── Jira tasks active on this day ─────────────────────────────────────────
    jira = get_jira()
    emp_jira = jira[jira["assignee"] == employee]

    active_tasks = emp_jira[
        (emp_jira["started_date"].notna()) &
        (emp_jira["started_date"] <= ts_date) &
        (emp_jira["completed_date"] >= ts_date)
    ]

    # Spread Jira tasks across times not taken by meetings/commits
    used_minutes = set()
    for e in events:
        t = int(e["start"][11:13]) * 60 + int(e["start"][14:16])
        used_minutes.add(t)

    jira_slots = _spread_minutes(len(active_tasks))

    for slot, (_, row) in zip(jira_slots, active_tasks.iterrows()):
        # Avoid collision with real events
        while slot in used_minutes and slot < WORK_END - 15:
            slot += 15
        used_minutes.add(slot)

        status   = row.get("status", "in_progress")
        priority = row.get("priority", "Medium")
        key      = row.get("key", "")
        title    = row.get("title", "Task")
        project  = row.get("project", "")

        badge = "In Progress"
        if status in ("closed", "done"):
            badge = "Completed"
        elif status == "in_review":
            badge = "In Review"

        # Format the title so _parse_jira_event can parse it
        formatted_title = f"{badge}: {key} — {title[:80]}"

        events.append({
            "source":           "jira",
            "activity_type":    row.get("type", "Task"),
            "title":            formatted_title,
            "start":            _fmt_start(target_date, slot),
            "duration_minutes": 60,
            "project":          project,
            "priority":         priority,
        })

    override = _DAY_OVERRIDES.get((employee, target_date))
    if override:
        events = [e for e in events if e["title"] not in override["drop_titles"]]
        for e in events:
            if e["source"] == "jira":
                for key, minutes in override["jira_durations"].items():
                    if f": {key} " in e["title"]:
                        e["duration_minutes"] = minutes

    # Sort by time
    events.sort(key=lambda e: e["start"])
    return events


# Concatene load_events_for_day sur une plage de dates (bornes incluses).
def load_events_for_range(employee: str, start_date: date, end_date: date) -> list[dict[str, Any]]:
    """Return all digital trace events for one employee across a date range (inclusive)."""
    events: list[dict[str, Any]] = []
    d = start_date
    while d <= end_date:
        events.extend(load_events_for_day(employee, d))
        d += timedelta(days=1)
    events.sort(key=lambda e: e["start"])
    return events
