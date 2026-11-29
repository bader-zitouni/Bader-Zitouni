from __future__ import annotations

from datetime import date
from typing import Any

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from ..services.ai_calendar import stream_analysis, stream_day_analysis, stream_daily_report
from ..services.day_timeline import build_day_timeline
from ..services.workload import predict_workload, predict_team_day
from ..services.employee_events import load_events_for_day
from ..services.hr_chat import stream_hr_chat

router = APIRouter()


# Corps de requête pour l'analyse mensuelle IA (membre, mois, événements bruts du calendrier)
class AnalyzeRequest(BaseModel):
    member: str
    month: str
    events: list[dict[str, Any]]


# Corps de requête pour les endpoints qui analysent une seule journée
class DayRequest(BaseModel):
    date: str
    events: list[dict[str, Any]]


# Endpoint POST /ai-calendar/analyze - diffuse (stream) une analyse mensuelle de charge de travail
# générée par Ollama à partir des événements du membre. Fait appel à stream_analysis() dans services/ai_calendar.py.
@router.post("/analyze", summary="Stream monthly AI workload analysis")
def post_analyze(req: AnalyzeRequest) -> StreamingResponse:
    try:
        return StreamingResponse(
            stream_analysis(req.member, req.month, req.events),
            media_type="text/plain; charset=utf-8",
        )
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Ollama error: {exc}") from exc


# Endpoint POST /ai-calendar/day - diffuse une narration IA heure par heure pour une journée donnée.
# Fait appel à stream_day_analysis() dans services/ai_calendar.py.
@router.post("/day", summary="Stream AI hour-by-hour timeline for a specific day")
def post_day(req: DayRequest) -> StreamingResponse:
    try:
        return StreamingResponse(
            stream_day_analysis(req.date, req.events),
            media_type="text/plain; charset=utf-8",
        )
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Ollama error: {exc}") from exc


# Endpoint POST /ai-calendar/day-timeline - construit la timeline structurée (activités + créneaux vides)
# au format JSON utilisé par l'UI calendrier. Fait appel à build_day_timeline() dans services/day_timeline.py.
# Ne fait PAS appel à Ollama (rapide, pas de génération de texte).
@router.post("/day-timeline", summary="Structured day timeline (activities + gaps, JSON)")
def post_day_timeline(req: DayRequest) -> dict:
    """Returns the AI timeline format used by the calendar UI."""
    payload = build_day_timeline(req.date, req.events)
    return payload


# ── ML-powered daily report endpoints ────────────────────────────────────────

# Corps de requête pour les endpoints de prédiction/rapport de charge basés sur le modèle ML
class DailyReportRequest(BaseModel):
    employee: str
    date: str   # YYYY-MM-DD


# Endpoint POST /ai-calendar/daily-report/predict - prédit le niveau de charge de travail d'un employé
# pour un jour donné via le modèle ML entraîné. Fait appel à predict_workload() dans services/workload.py.
@router.post("/daily-report/predict", summary="Predict workload level for one employee on one day")
def post_predict(req: DailyReportRequest) -> dict:
    """
    Returns ML workload prediction + all computed indicators.
    Does NOT call Ollama — fast, JSON only.
    """
    try:
        target = date.fromisoformat(req.date)
        return predict_workload(req.employee, target)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


# Endpoint POST /ai-calendar/daily-report/stream - combine prédiction ML (predict_workload) puis
# génère un rapport manager en langage naturel diffusé via Ollama (stream_daily_report).
# Fait appel à services/workload.py et services/ai_calendar.py.
@router.post("/daily-report/stream", summary="Stream AI natural language report for one employee")
def post_daily_report_stream(req: DailyReportRequest) -> StreamingResponse:
    """
    1. Computes daily features from the 3 CSV sources
    2. Predicts workload label with the trained ML model
    3. Streams a natural language manager report via Ollama
    """
    try:
        target     = date.fromisoformat(req.date)
        prediction = predict_workload(req.employee, target)
        return StreamingResponse(
            stream_daily_report(prediction),
            media_type="text/plain; charset=utf-8",
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Error: {exc}") from exc


# Endpoint GET /ai-calendar/csv-overview - calcule un aperçu de charge pour toute l'équipe sur un mois,
# en lisant directement les CSV Jira/GitLab/Outlook (via services/csv_loader.py) sans passer par la BDD.
@router.get("/csv-overview", summary="Real team overview computed directly from CSV datasets")
def get_csv_overview(month: str | None = None) -> dict:
    """
    Computes real workload stats for all employees from the 3 CSV files.
    Does NOT use the SQLite DB — reads Jira, GitLab and Outlook datasets directly.
    """
    import datetime as _dt
    from ..services.csv_loader import get_jira, get_gitlab, get_outlook, _DATASETS_DIR
    import csv as _csv

    if not month:
        month = _dt.date.today().strftime("%Y-%m")

    year, mo = int(month[:4]), int(month[5:7])
    d = _dt.date(year, mo, 1)
    work_days = 0
    while d.month == mo:
        if d.weekday() < 5:
            work_days += 1
        d += _dt.timedelta(days=1)

    jira   = get_jira()
    gitlab = get_gitlab()
    outlook = get_outlook()

    # Filter to month
    jira_m   = jira[jira["created_date"].dt.to_period("M") == f"{year}-{mo:02d}"]
    gitlab_m = gitlab[gitlab["date"].apply(lambda x: x.year == year and x.month == mo)]
    outlook_m = outlook[outlook["start_datetime"].dt.to_period("M") == f"{year}-{mo:02d}"]

    # Load employees list
    emp_path = _DATASETS_DIR / "employees.csv"
    employees = list(_csv.DictReader(emp_path.open(encoding="utf-8")))
    emp_usernames = [e["username"] for e in employees]

    # Per-employee Jira counts (by assignee)
    jira_counts = jira_m.groupby("assignee").size().to_dict() if len(jira_m) > 0 else {}

    # Per-employee GitLab counts (username = part before @ in email)
    gitlab_counts = gitlab_m.groupby("username").size().to_dict() if len(gitlab_m) > 0 else {}

    # Per-employee Outlook counts (employee appears as organizer OR in attendees)
    # Explode attendees column
    outlook_org = outlook_m.groupby("organizer").size().to_dict() if len(outlook_m) > 0 else {}

    # Build attendee lookup: for each meeting, split attendees and count per person
    outlook_att: dict[str, int] = {}
    if len(outlook_m) > 0:
        for _, row in outlook_m.iterrows():
            atts = str(row.get("attendees", "") or "").split(";")
            for att in atts:
                att = att.strip()
                if att:
                    outlook_att[att] = outlook_att.get(att, 0) + 1

    # Outlook active days per employee (meetings they organized or attended)
    outlook_days: dict[str, set] = {}
    if len(outlook_m) > 0:
        for _, row in outlook_m.iterrows():
            day = str(row["start_datetime"])[:10]
            org = str(row.get("organizer", "") or "").strip()
            if org:
                outlook_days.setdefault(org, set()).add(day)
            atts = str(row.get("attendees", "") or "").split(";")
            for att in atts:
                att = att.strip()
                if att:
                    outlook_days.setdefault(att, set()).add(day)

    # Outlook minutes per employee
    outlook_mins: dict[str, int] = {}
    if len(outlook_m) > 0:
        for _, row in outlook_m.iterrows():
            dur = int(row.get("duration_minutes", 0) or 0)
            org = str(row.get("organizer", "") or "").strip()
            if org:
                outlook_mins[org] = outlook_mins.get(org, 0) + dur
            atts = str(row.get("attendees", "") or "").split(";")
            for att in atts:
                att = att.strip()
                if att:
                    outlook_mins[att] = outlook_mins.get(att, 0) + dur

    # GitLab active days
    gitlab_days: dict[str, set] = {}
    if len(gitlab_m) > 0:
        for _, row in gitlab_m.iterrows():
            u = str(row["username"])
            gitlab_days.setdefault(u, set()).add(str(row["date"]))

    # Jira active days
    jira_days: dict[str, set] = {}
    if len(jira_m) > 0:
        for _, row in jira_m.iterrows():
            u = str(row["assignee"])
            jira_days.setdefault(u, set()).add(str(row["created_date"])[:10])

    result = []
    for emp in employees:
        u = emp["username"]
        jira_c   = jira_counts.get(u, 0)
        gitlab_c = gitlab_counts.get(u, 0)
        outlook_c = (outlook_org.get(u, 0) + outlook_att.get(u, 0))

        total_act = jira_c + gitlab_c + outlook_c
        if total_act == 0:
            continue  # skip completely inactive employees

        active_days_set = (
            jira_days.get(u, set()) |
            gitlab_days.get(u, set()) |
            outlook_days.get(u, set())
        )
        active_days = len(active_days_set)

        # Estimated minutes: gitlab*45 + jira*30 + outlook actual minutes
        est_min = gitlab_c * 45 + jira_c * 30 + outlook_mins.get(u, 0)
        avg_min = est_min / active_days if active_days else 0

        if avg_min >= 528:   # >110% of 8h
            alert = {"level": "overloaded", "label": "Surcharge",        "color": "#dc2626"}
        elif avg_min >= 360: # 75–110%
            alert = {"level": "high",       "label": "Charge élevée",    "color": "#d97706"}
        elif avg_min >= 144: # 30–75%
            alert = {"level": "normal",     "label": "Charge normale",   "color": "#059669"}
        else:
            alert = {"level": "low",        "label": "Faible activité",  "color": "#3b82f6"}

        result.append({
            "resource_id": hash(u) % 100000,
            "label": u,
            "full_name": f"{emp['first']} {emp['last']}",
            "team": emp["team"],
            "is_lead": emp["is_lead"] == "True",
            "total_activities": total_act,
            "total_minutes": est_min,
            "active_days": active_days,
            "work_days": work_days,
            "avg_min_per_day": round(avg_min),
            "by_source": {"jira": jira_c, "gitlab": gitlab_c, "outlook": outlook_c},
            "alert": alert,
        })

    result.sort(key=lambda r: -r["total_activities"])
    return {"month": month, "work_days": work_days, "members": result}


# Endpoint GET /ai-calendar/csv-comparison - compare la charge d'un employé entre deux mois,
# en recalculant les statistiques (Jira/GitLab/Outlook) pour chaque période via la sous-fonction _stats.
@router.get("/csv-comparison", summary="Two-month comparison from CSV datasets")
def get_csv_comparison(member: str, month1: str, month2: str) -> dict:
    """Compare two months for one employee, reading directly from CSV files."""
    import datetime as _dt
    from ..services.csv_loader import get_jira, get_gitlab, get_outlook

    # Calcule les statistiques d'activité (Jira/GitLab/Outlook) d'un employé pour un mois donné
    def _stats(month: str) -> dict:
        year, mo = int(month[:4]), int(month[5:7])
        d = _dt.date(year, mo, 1)
        wdays = 0
        while d.month == mo:
            if d.weekday() < 5: wdays += 1
            d += _dt.timedelta(days=1)

        jira   = get_jira()
        gitlab = get_gitlab()
        outlook = get_outlook()

        jira_m   = jira[(jira["created_date"].dt.year == year) & (jira["created_date"].dt.month == mo)]
        gitlab_m = gitlab[gitlab["date"].apply(lambda x: x.year == year and x.month == mo)]
        outlook_m = outlook[(outlook["start_datetime"].dt.year == year) & (outlook["start_datetime"].dt.month == mo)]

        jira_c   = int((jira_m["assignee"] == member).sum())
        gitlab_c = int((gitlab_m["username"] == member).sum())

        # Outlook: organizer + attendee
        # Vérifie si l'employé apparaît comme organisateur ou participant d'une réunion Outlook
        def _in_outlook(row):
            if str(row.get("organizer", "") or "") == member:
                return True
            atts = str(row.get("attendees", "") or "").split(";")
            return member in [a.strip() for a in atts]

        if len(outlook_m) > 0:
            outlook_rows = outlook_m[outlook_m.apply(_in_outlook, axis=1)]
            outlook_c    = len(outlook_rows)
            outlook_min  = int(outlook_rows["duration_minutes"].fillna(0).sum())
        else:
            outlook_c   = 0
            outlook_min = 0

        jira_days_set   = set(str(d)[:10] for d in jira_m[jira_m["assignee"] == member]["created_date"] if pd.notna(d)) if jira_c > 0 else set()
        gitlab_days_set = set(str(d) for d in gitlab_m[gitlab_m["username"] == member]["date"]) if gitlab_c > 0 else set()
        outlook_days_set: set = set()
        if outlook_c > 0:
            for d in outlook_rows["start_datetime"]:
                outlook_days_set.add(str(d)[:10])

        active_days = len(jira_days_set | gitlab_days_set | outlook_days_set)
        total_min   = gitlab_c * 45 + jira_c * 30 + outlook_min

        return {
            "month": month,
            "total_activities": jira_c + gitlab_c + outlook_c,
            "total_minutes": total_min,
            "active_days": active_days,
            "work_days": wdays,
            "by_source": {"jira": jira_c, "gitlab": gitlab_c, "outlook": outlook_c},
        }

    import pandas as pd
    return {"member": member, "period1": _stats(month1), "period2": _stats(month2)}


# Endpoint GET /ai-calendar/employees - liste les employés depuis employees.csv, filtrable par équipe
@router.get("/employees", summary="List all employees from the enterprise CSV")
def get_employees(team: str | None = Query(None)) -> list[dict]:
    import csv
    from ..services.csv_loader import _DATASETS_DIR
    path = _DATASETS_DIR / "employees.csv"
    rows = list(csv.DictReader(path.open(encoding="utf-8")))
    if team:
        rows = [r for r in rows if r["team"] == team]
    return rows


# Endpoint GET /ai-calendar/teams - retourne la liste des équipes distinctes présentes dans employees.csv
@router.get("/teams", summary="List all teams")
def get_teams() -> list[str]:
    import csv
    from ..services.csv_loader import _DATASETS_DIR
    path = _DATASETS_DIR / "employees.csv"
    rows = list(csv.DictReader(path.open(encoding="utf-8")))
    return sorted(set(r["team"] for r in rows))


# Endpoint GET /ai-calendar/daily-report/team - prédit la charge ML de tous les employés (ou d'une équipe)
# pour une journée donnée. Fait appel à predict_team_day() dans services/workload.py.
@router.get("/daily-report/team", summary="Predict workload for all employees on a given day")
def get_team_day(
    target_date: str = Query(..., description="YYYY-MM-DD"),
    team: str | None = Query(None, description="Filter by team name"),
) -> list[dict]:
    """
    Returns ML workload predictions for every employee (or one team) on a given day.
    Fast — no Ollama call.
    """
    try:
        d = date.fromisoformat(target_date)
        return predict_team_day(d, team)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


# ── HR Employee Calendar endpoints ────────────────────────────────────────────

# Endpoint GET /ai-calendar/employee-calendar - reconstruit le planning horaire d'un employé pour un jour donné,
# à destination des RH (sans jargon technique). Fait appel à load_events_for_day() (services/employee_events.py)
# puis build_day_timeline() (services/day_timeline.py) pour combler les creux entre traces réelles.
@router.get("/employee-calendar", summary="Hour-by-hour calendar for one employee on one day")
def get_employee_calendar(
    employee: str = Query(..., description="Employee username"),
    target_date: str = Query(..., description="YYYY-MM-DD"),
) -> dict:
    """
    Returns a structured hour-by-hour timeline of what one employee did during the day.
    Automatically loads traces from Jira, Outlook and GitLab.
    Gaps between traces are inferred (predicted work blocks).
    Designed for the HR department — no technical jargon.
    """
    try:
        d      = date.fromisoformat(target_date)
        events = load_events_for_day(employee, d)
        return build_day_timeline(target_date, events)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


# Endpoint GET /ai-calendar/employee-calendar/stream - diffuse une timeline complète + résumé IA (Ollama)
# pour la journée d'un employé. Combine load_events_for_day() et stream_day_analysis() (services/ai_calendar.py).
@router.get("/employee-calendar/stream", summary="Stream AI narrative for one employee's day")
def get_employee_calendar_stream(
    employee: str = Query(..., description="Employee username"),
    target_date: str = Query(..., description="YYYY-MM-DD"),
) -> StreamingResponse:
    """
    Streams a full inferred timeline + one-sentence Ollama summary for the day.
    Combines digital trace events with AI-predicted work blocks for a complete picture.
    """
    try:
        d      = date.fromisoformat(target_date)
        events = load_events_for_day(employee, d)
        return StreamingResponse(
            stream_day_analysis(target_date, events),
            media_type="text/plain; charset=utf-8",
        )
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Error: {exc}") from exc


# ── HR Chat (RAG + Ollama streaming) ─────────────────────────────────────────

# Représente un message d'historique de conversation (rôle utilisateur ou assistant)
class ChatMessage(BaseModel):
    role: str   # "user" | "assistant"
    content: str

# Corps de requête du chat RH : question, mois de référence et historique de conversation
class ChatRequest(BaseModel):
    question: str
    month: str = "2025-10"
    history: list[ChatMessage] = []

# Endpoint POST /ai-calendar/chat - chatbot RH en streaming : détecte l'intention de la question,
# construit un contexte RAG à partir des CSV, puis diffuse la réponse via Ollama.
# Fait appel à stream_hr_chat() dans services/hr_chat.py.
@router.post("/chat", summary="HR chat — RAG from CSV datasets + Ollama streaming")
def post_hr_chat(req: ChatRequest) -> StreamingResponse:
    """
    Receives a natural language question from the HR manager.
    Detects intent, loads relevant CSV data, builds context, streams Ollama response.
    """
    try:
        history = [{"role": m.role, "content": m.content} for m in req.history]
        return StreamingResponse(
            stream_hr_chat(req.question, req.month, history),
            media_type="text/plain; charset=utf-8",
        )
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Ollama error: {exc}") from exc
