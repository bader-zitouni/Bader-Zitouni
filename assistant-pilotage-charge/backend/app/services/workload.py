from __future__ import annotations

import os
from datetime import date, datetime
from functools import lru_cache
from pathlib import Path
from typing import Any

import joblib
import pandas as pd

from .csv_loader import get_gitlab, get_jira, get_outlook

_MODEL_PATH = Path(os.getenv("WORKLOAD_MODEL_PATH",
                              Path(__file__).parents[1] / "workload_model.pkl"))

WORK_DAY_MINUTES = 480
COMMIT_MINUTES   = 30
TASK_MINUTES     = 60

LABEL_COLORS = {
    "Overloaded": "#e74c3c",
    "High":       "#e67e22",
    "Normal":     "#2ecc71",
    "Low":        "#95a5a6",
}


# Charge (et met en cache) le modèle ML de prédiction de charge (workload_model.pkl),
# entraîné hors-ligne (Google Colab) puis déposé dans backend/app/.
@lru_cache(maxsize=1)
def _load_model() -> dict:
    if not _MODEL_PATH.exists():
        raise FileNotFoundError(
            f"workload_model.pkl not found at {_MODEL_PATH}. "
            "Train the model in Google Colab and place the file in backend/app/"
        )
    return joblib.load(_MODEL_PATH)


# Calcule les 14 indicateurs (features) à partir des traces Jira/GitLab/Outlook d'un employé
# pour une date donnée ; ces features alimentent ensuite le modèle ML dans predict_workload.
def compute_features(employee: str, target_date: date) -> dict[str, float]:
    """Compute the 14 ML features for one (employee, date) pair."""
    jira    = get_jira()
    outlook = get_outlook()
    gitlab  = get_gitlab()

    # ── Outlook ──────────────────────────────────────────────────────────────
    # Employee appears as organizer OR in attendees
    def _in_meeting(row) -> bool:
        if row["organizer"] == employee:
            return True
        attendees = str(row.get("attendees") or "")
        return employee in [a.strip() for a in attendees.split(";")]

    day_meetings = outlook[outlook["date"] == target_date]
    emp_meetings = day_meetings[day_meetings.apply(_in_meeting, axis=1)]

    meeting_count   = len(emp_meetings)
    meeting_minutes = int(emp_meetings["duration_minutes"].sum()) if meeting_count else 0
    meeting_types   = int(emp_meetings["meeting_type"].nunique()) if meeting_count else 0

    # ── GitLab ────────────────────────────────────────────────────────────────
    day_commits  = gitlab[(gitlab["username"] == employee) & (gitlab["date"] == target_date)]
    commit_count       = len(day_commits)
    projects_committed = int(day_commits["project_ref"].nunique()) if commit_count else 0

    # ── Jira ─────────────────────────────────────────────────────────────────
    ts = pd.Timestamp(target_date)
    emp_jira = jira[jira["assignee"] == employee]
    active   = emp_jira[
        (emp_jira["started_date"].notna()) &
        (emp_jira["started_date"] <= ts) &
        (emp_jira["completed_date"] >= ts)
    ]
    completed_today = emp_jira[
        emp_jira["completed_date"].dt.date == target_date
    ]

    jira_active_tasks    = len(active)
    jira_completed_tasks = len(completed_today)
    jira_high_priority   = int(active["priority"].isin(["High", "Critical"]).sum())
    jira_projects_active = int(active["project"].nunique()) if jira_active_tasks else 0

    # ── Derived ───────────────────────────────────────────────────────────────
    taux_activite = (
        meeting_minutes +
        commit_count    * COMMIT_MINUTES +
        jira_active_tasks * TASK_MINUTES
    ) / WORK_DAY_MINUTES

    taux_dispersion = jira_projects_active + projects_committed

    d = datetime.combine(target_date, datetime.min.time())
    day_of_week = d.weekday()

    return {
        "meeting_count":        meeting_count,
        "meeting_minutes":      meeting_minutes,
        "meeting_types":        meeting_types,
        "commit_count":         commit_count,
        "projects_committed":   projects_committed,
        "jira_active_tasks":    jira_active_tasks,
        "jira_completed_tasks": jira_completed_tasks,
        "jira_high_priority":   jira_high_priority,
        "jira_projects_active": jira_projects_active,
        "taux_activite":        round(taux_activite, 3),
        "taux_dispersion":      taux_dispersion,
        "day_of_week":          day_of_week,
        "is_monday":            int(day_of_week == 0),
        "is_friday":            int(day_of_week == 4),
    }


# Prédit le niveau de charge (Overloaded/High/Normal/Low) d'un employé pour un jour donné
# en appliquant le modèle ML chargé sur les features calculées. Utilisée par ai_calendar.py
# (stream_daily_report) et exposée via le routeur backend/app/routers/ai_calendar.py.
def predict_workload(employee: str, target_date: date) -> dict[str, Any]:
    """
    Returns workload prediction + all indicators for one employee on one day.
    """
    bundle   = _load_model()
    model    = bundle["model"]
    le       = bundle["label_encoder"]
    features = bundle["features"]

    indicators = compute_features(employee, target_date)

    sample    = pd.DataFrame([indicators])[features]
    pred_enc  = model.predict(sample)[0]
    proba     = model.predict_proba(sample)[0]
    label     = le.inverse_transform([pred_enc])[0]
    confidence = round(float(proba.max()) * 100, 1)

    # Map each class to its probability
    class_probas = {
        le.inverse_transform([i])[0]: round(float(p) * 100, 1)
        for i, p in enumerate(proba)
    }

    return {
        "employee":      employee,
        "date":          target_date.isoformat(),
        "label":         label,
        "confidence":    confidence,
        "color":         LABEL_COLORS.get(label, "#999"),
        "probabilities": class_probas,
        "indicators":    indicators,
    }


# Applique predict_workload à tous les employés (ou à une équipe filtrée) pour une date donnée ;
# utilisée pour les vues agrégées de charge par équipe côté routeur ai_calendar.py.
def predict_team_day(target_date: date, team: str | None = None) -> list[dict[str, Any]]:
    """Predict workload for all employees (or one team) on a given day."""
    from .csv_loader import all_employees, _DATASETS_DIR
    import csv

    employees_path = _DATASETS_DIR / "employees.csv"
    all_emps: list[dict] = []
    with employees_path.open(encoding="utf-8") as f:
        all_emps = list(csv.DictReader(f))

    if team:
        all_emps = [e for e in all_emps if e["team"] == team]

    results = []
    for emp in all_emps:
        try:
            result = predict_workload(emp["username"], target_date)
            result["team"]      = emp["team"]
            result["full_name"] = f"{emp['first']} {emp['last']}"
            results.append(result)
        except Exception:
            pass

    return sorted(results, key=lambda r: r["label"])
