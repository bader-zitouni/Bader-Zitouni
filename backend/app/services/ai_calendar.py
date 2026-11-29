from __future__ import annotations

import datetime
import os
from typing import Any, Generator

import ollama

_MODEL = os.getenv("OLLAMA_MODEL", "llama3.2:1b")

_SYSTEM_DAILY = """You are an expert workforce analyst assistant for a large software company.
You receive structured data about one employee's digital activity on a specific day
(meetings from Outlook, commits from GitLab, tasks from Jira) plus a workload prediction
from a trained machine learning model.

Your job: write a clear, factual daily workload report for the employee's manager.

Rules:
- Always start with the ML workload label (Overloaded / High / Normal / Low)
- Reference exact numbers from the data (minutes, counts, project names)
- Be concise — managers read many reports
- Write in English
- Use markdown: ## headers and - bullet points
- Never invent data not present in the input"""


# Construit le prompt utilisateur envoyé à Ollama pour générer le rapport journalier :
# formate la prédiction ML (label, confiance, indicateurs) en texte lisible par le LLM.
def _build_daily_report_prompt(prediction: dict[str, Any]) -> str:
    emp        = prediction["employee"]
    date       = prediction["date"]
    label      = prediction["label"]
    confidence = prediction["confidence"]
    ind        = prediction["indicators"]
    probas     = prediction.get("probabilities", {})

    taux_pct = round(ind["taux_activite"] * 100, 1)
    probas_str = "  ".join(f"{k}: {v}%" for k, v in sorted(probas.items()))

    return f"""Daily workload report for employee: {emp}
Date: {date}

ML MODEL PREDICTION
  Label      : {label}
  Confidence : {confidence}%
  All probabilities: {probas_str}

INDICATORS COMPUTED FROM DIGITAL TRACES
  Outlook (meetings):
    - Meetings attended   : {ind['meeting_count']}
    - Total meeting time  : {ind['meeting_minutes']} minutes ({ind['meeting_minutes']//60}h {ind['meeting_minutes']%60}min)
    - Meeting types       : {ind['meeting_types']} distinct types

  GitLab (code):
    - Commits today       : {ind['commit_count']}
    - Projects committed  : {ind['projects_committed']}

  Jira (tasks):
    - Active tasks today  : {ind['jira_active_tasks']}
    - Completed today     : {ind['jira_completed_tasks']}
    - High/Critical prio  : {ind['jira_high_priority']}
    - Active projects     : {ind['jira_projects_active']}

  Derived:
    - Taux d'activite     : {taux_pct}% of an 8h workday
    - Taux de dispersion  : {ind['taux_dispersion']} active projects (Jira + GitLab)
    - Day of week         : {'Monday' if ind['is_monday'] else 'Friday' if ind['is_friday'] else ['Mon','Tue','Wed','Thu','Fri'][ind['day_of_week']]}

Write the report with exactly these 4 sections:

## Workload Level
State the ML label and confidence. In 1-2 sentences justify it with the key numbers above.

## Activity Summary
3-4 bullet points describing what this employee did today based on the data.

## Risk Signals
List any warning signs (overloaded meetings, too many projects, high priority tasks). If none, write "None detected."

## Manager Recommendation
1-2 concrete actions the manager can take based on today's data."""


# Génère en streaming le rapport de charge journalier via Ollama.
# Appelée par backend/app/routers/ai_calendar.py pour l'endpoint de rapport quotidien.
def stream_daily_report(prediction: dict[str, Any]) -> Generator[str, None, None]:
    prompt = _build_daily_report_prompt(prediction)
    for chunk in ollama.chat(
        model=_MODEL,
        messages=[
            {"role": "system", "content": _SYSTEM_DAILY},
            {"role": "user",   "content": prompt},
        ],
        stream=True,
    ):
        content = chunk.get("message", {}).get("content", "")
        if content:
            yield content

_SYSTEM_MONTHLY = """You are an expert workforce analyst for a software engineering team at Vermeg.
Analyze an employee's digital activity traces and produce a clear, specific workload report.

Data sources:
- GitLab: commits, merge requests, code reviews → development intensity
- Jira: ticket creation, transitions → task management progress
- Outlook: meetings, calendar events → collaboration and communication load

Rules:
- Reference actual dates, counts and durations from the data
- Never give generic tool-switching advice — each tool has a distinct purpose
- Suggest schedule improvements based on observed patterns only
- Output clean markdown with ## headers and - bullet points"""


# ── Monthly analysis ──────────────────────────────────────────────────────────

# Agrège les événements (Jira/GitLab/Outlook) d'un employé sur un mois et construit
# le prompt d'analyse mensuelle (répartition par source, jours actifs/inactifs, pics d'activité).
def _build_monthly_prompt(member: str, month: str, events: list[dict[str, Any]]) -> str:
    by_source: dict[str, int] = {}
    by_source_min: dict[str, int] = {}
    by_day: dict[str, list] = {}
    activity_types: dict[str, int] = {}

    for e in events:
        src = e.get("source", "unknown")
        mins = e.get("duration_minutes", 0)
        by_source[src] = by_source.get(src, 0) + 1
        by_source_min[src] = by_source_min.get(src, 0) + mins
        day = (e.get("start") or "")[:10]
        if day:
            by_day.setdefault(day, []).append(e)
        atype = e.get("activity_type", "unknown")
        activity_types[atype] = activity_types.get(atype, 0) + 1

    total_min = sum(e.get("duration_minutes", 0) for e in events)
    active_days = len(by_day)

    year, mo = int(month[:4]), int(month[5:7])
    all_workdays: list[str] = []
    d = datetime.date(year, mo, 1)
    while d.month == mo:
        if d.weekday() < 5:
            all_workdays.append(d.isoformat())
        d += datetime.timedelta(days=1)
    inactive = [day for day in all_workdays if day not in by_day]

    source_lines = "\n".join(
        f"  - {src}: {count} activities ({by_source_min.get(src, 0)} min)"
        for src, count in sorted(by_source.items(), key=lambda x: -x[1])
    )
    type_lines = "\n".join(
        f"  - {t}: {c}" for t, c in sorted(activity_types.items(), key=lambda x: -x[1])
    )
    top_days = sorted(by_day.items(), key=lambda x: -len(x[1]))[:5]
    top_day_lines = "\n".join(
        f"  - {day}: {len(evts)} activities, "
        f"{sum(e.get('duration_minutes', 0) for e in evts)} min "
        f"[{', '.join(sorted({e.get('source', '?') for e in evts}))}]"
        for day, evts in top_days
    )

    return f"""Analyze the workload for engineer "{member}" — {month}.

Total activities: {len(events)}
Total tracked time: {total_min} min ({total_min // 60}h {total_min % 60}min)
Active days: {active_days} / {len(all_workdays)} working days
Inactive working days ({len(inactive)}): {', '.join(inactive) or 'none'}

By source:
{source_lines}

Activity types:
{type_lines}

Top 5 busiest days:
{top_day_lines}

Write a report with exactly these 4 sections:

## 1. Workload Level
Rate: Low / Medium / High / Overloaded. Justify with specific numbers (avg/day, peak days, total hours).

## 2. Key Observations
3–5 specific bullet points referencing actual dates, sources and patterns.

## 3. Recommendations
2–3 concrete, actionable suggestions for the manager based solely on the observed data.

## 4. Suggested Weekly Schedule (Next Month)
Monday–Friday template with specific morning/afternoon time blocks matching this employee's work style."""


# Génère en streaming le rapport d'analyse mensuelle de charge via Ollama.
# Appelée par backend/app/routers/ai_calendar.py pour l'endpoint d'analyse mensuelle.
def stream_analysis(
    member: str, month: str, events: list[dict[str, Any]]
) -> Generator[str, None, None]:
    prompt = _build_monthly_prompt(member, month, events)
    for chunk in ollama.chat(
        model=_MODEL,
        messages=[
            {"role": "system", "content": _SYSTEM_MONTHLY},
            {"role": "user", "content": prompt},
        ],
        stream=True,
    ):
        content = chunk.get("message", {}).get("content", "")
        if content:
            yield content


# ── Day timeline — deterministic gap inference ────────────────────────────────

# Convertit un timestamp ISO ("...THH:MM...") en minutes depuis minuit.
def _to_min(iso: str) -> int | None:
    try:
        if len(iso) >= 16:
            return int(iso[11:13]) * 60 + int(iso[14:16])
    except (ValueError, IndexError):
        pass
    return None


# Formate des minutes depuis minuit en heure "HH:MM".
def _fmt_min(m: int) -> str:
    return f"{m // 60:02d}:{m % 60:02d}"


# Formate une durée en minutes en texte lisible ("1h30min").
def _fmt_dur(m: int) -> str:
    if m >= 60:
        h, rest = m // 60, m % 60
        return f"{h}h{rest:02d}min" if rest else f"{h}h"
    return f"{m}min"


# Devine (règles heuristiques, sans IA) l'activité probable sur un créneau sans trace,
# en se basant sur l'heure et le prochain/précédent événement réel (Jira/GitLab/Outlook).
def _predicted_activity_for_block(
    start_min: int,
    end_min: int,
    next_event: dict[str, Any] | None,
    prev_event: dict[str, Any] | None,
    events: list[dict[str, Any]],
) -> str:
    next_src = (next_event or {}).get("source", "")
    next_title = (next_event or {}).get("title") or (next_event or {}).get("activity_type", "")
    prev_src = (prev_event or {}).get("source", "")
    jira_count = sum(1 for e in events if e.get("source") == "jira")
    gitlab_count = sum(1 for e in events if e.get("source") == "gitlab")
    outlook_count = sum(1 for e in events if e.get("source") == "outlook")

    if start_min < 10 * 60:
        return "(Prédit) Routine matinale : consultation des e-mails, revue des priorités et planification de la journée."
    if start_min < 12 * 60:
        if next_src == "jira" or jira_count >= gitlab_count:
            return "(Prédit) Revue du backlog et préparation des tâches avant l'activité Jira enregistrée."
        if next_src == "gitlab":
            return f"(Prédit) Travail de développement concentré en vue du prochain commit GitLab : {next_title}."
        return "(Prédit) Travail de projet concentré et préparation de la prochaine activité enregistrée."
    if start_min >= 12 * 60 and end_min <= 13 * 60 + 30:
        return "(Prédit) Pause déjeuner ou pause personnelle."
    if start_min < 14 * 60:
        if outlook_count:
            return "(Prédit) Coordination d'équipe, suivi de réunion ou réponse aux messages."
        return "(Prédit) Planification de l'après-midi, clarification des tâches et coordination avec l'équipe."
    if start_min < 16 * 60:
        if next_src == "gitlab":
            return f"(Prédit) Session de développement approfondie menant au commit GitLab : {next_title}."
        if prev_src == "jira" and next_src == "gitlab":
            return "(Prédit) Travail d'implémentation après les mises à jour Jira, préparation des modifications pour GitLab."
        return "(Prédit) Travail concentré sur les tâches assignées ou l'implémentation d'une fonctionnalité."
    if start_min < 17 * 60:
        if next_src == "gitlab":
            return f"(Prédit) Finalisation, tests ou préparation du code avant le commit : {next_title}."
        return "(Prédit) Revue, tests, documentation ou finalisation des détails restants."
    return "(Prédit) Fin de journée : documentation de l'avancement et vérification des derniers messages."


# Découpe un intervalle "trou" en sous-blocs alignés sur les heures pleines et la pause
# déjeuner, puis génère une ligne de timeline prédite pour chaque sous-bloc.
def _split_predicted_gap(
    start_min: int,
    end_min: int,
    next_event: dict[str, Any] | None,
    prev_event: dict[str, Any] | None,
    events: list[dict[str, Any]],
) -> Generator[str, None, None]:
    if end_min <= start_min:
        return

    boundaries = {end_min}
    for hour in range(10, 18):
        boundary = hour * 60
        if start_min < boundary < end_min:
            boundaries.add(boundary)
    if start_min < 12 * 60 < end_min:
        boundaries.add(12 * 60)
    if start_min < 13 * 60 + 30 < end_min:
        boundaries.add(13 * 60 + 30)

    cursor = start_min
    for boundary in sorted(boundaries):
        if boundary - cursor <= 0:
            continue
        text = _predicted_activity_for_block(cursor, boundary, next_event, prev_event, events)
        yield f"{_fmt_min(cursor)} - {_fmt_min(boundary)} — [PRÉDIT] {text}\n"
        cursor = boundary


def _infer_timeline(events: list[dict[str, Any]]) -> Generator[str, None, None]:
    """
    Streams a complete inferred workday.

    Rules:
    - 09:00-18:00 is the expected workday.
    - Gaps are filled with plausible predicted work blocks.
    - A gap before a GitLab commit is predicted as coding or finalization time.
    - Close Jira edits are grouped into one administrative burst.
    """
    WORK_START    = 9 * 60   # 540 min
    WORK_END      = 18 * 60  # 1080 min
    GAP_THRESHOLD = 15       # min
    DEV_THRESHOLD = 3        # min, because short pre-commit coding still matters
    BURST_WINDOW  = 4        # min — group events this close together

    timed: list[tuple[int, dict]] = []
    for e in events:
        t = _to_min(e.get("start", ""))
        if t is not None:
            timed.append((t, e))
    timed.sort(key=lambda x: x[0])

    if not timed:
        yield from _split_predicted_gap(WORK_START, WORK_END, None, None, events)
        return

    def _short(text: str, limit: int = 68) -> str:
        return text[:limit] + ("…" if len(text) > limit else "")

    def _event_label(e: dict[str, Any]) -> str:
        title = e.get("title") or e.get("activity_type", "activité")
        activity_type = e.get("activity_type") or "activité"
        project = e.get("project") or ""
        project_s = project.split("/")[-1] if "/" in project else project
        suffix = f" · {project_s}" if project_s else ""
        return f"{activity_type}: {_short(title)}{suffix}"

    cursor = WORK_START
    i = 0

    while i < len(timed):
        t0, e0 = timed[i]

        # Collect burst: consecutive events within BURST_WINDOW minutes
        burst: list[tuple[int, dict]] = [(t0, e0)]
        j = i + 1
        while j < len(timed) and timed[j][0] - t0 <= BURST_WINDOW:
            burst.append(timed[j])
            j += 1

        burst_start = burst[0][0]
        burst_end   = burst[-1][0]
        effective   = max(cursor, WORK_START)
        gap         = burst_start - effective

        # Fill time before this burst.
        if gap >= GAP_THRESHOLD or (burst[0][1].get("source") == "gitlab" and gap >= DEV_THRESHOLD):
            prev_event = timed[i - 1][1] if i > 0 else None
            yield from _split_predicted_gap(effective, burst_start, burst[0][1], prev_event, events)

        # Emit actual event burst as a small time block.
        if len(burst) == 1:
            t, e  = burst[0]
            src   = (e.get("source") or "?").upper()
            duration = max(1, int(e.get("duration_minutes") or 1)) if src == "OUTLOOK" else 1
            block_end = min(max(t + duration, t + 1), WORK_END)
            yield f"{_fmt_min(t)} - {_fmt_min(block_end)} — [{src}] {_event_label(e)}\n"
            cursor = max(block_end, t + 1)
        else:
            srcs  = {b[1].get("source", "?") for b in burst}
            src   = next(iter(srcs)).upper() if len(srcs) == 1 else "MIX"
            types = list({b[1].get("activity_type", "") for b in burst if b[1].get("activity_type")})
            block_end = min(max(burst_end, burst_start + 1), WORK_END)
            yield (
                f"{_fmt_min(burst_start)} - {_fmt_min(block_end)} — [{src}] "
                f"{len(burst)} actions groupées · {' · '.join(types[:3])}\n"
            )
            cursor = block_end

        i = j

    effective = max(cursor, WORK_START)
    gap = WORK_END - effective
    if gap >= GAP_THRESHOLD:
        prev_event = timed[-1][1] if timed else None
        yield from _split_predicted_gap(effective, WORK_END, None, prev_event, events)


# Point d'entrée principal : construit la timeline complète de la journée (déterministe)
# puis fait générer par Ollama une phrase de synthèse finale ("Note: ...").
# Appelée par backend/app/routers/ai_calendar.py pour l'endpoint de timeline journalière.
def stream_day_analysis(
    date: str, events: list[dict[str, Any]]
) -> Generator[str, None, None]:
    # 1. Deterministic inferred timeline (no LLM)
    yield from _infer_timeline(events)

    # 2. LLM generates only the final Note: sentence
    n_jira    = sum(1 for e in events if e.get("source") == "jira")
    n_gitlab  = sum(1 for e in events if e.get("source") == "gitlab")
    n_outlook = sum(1 for e in events if e.get("source") == "outlook")
    total_min = sum(e.get("duration_minutes", 0) for e in events)

    sorted_evts = sorted(events, key=lambda e: e.get("start", ""))
    first_t = _to_min(sorted_evts[0].get("start", "")) if sorted_evts else None
    last_t  = _to_min(sorted_evts[-1].get("start", "")) if sorted_evts else None
    span    = f"{_fmt_min(first_t)}–{_fmt_min(last_t)}" if first_t and last_t else "inconnue"

    note_prompt = (
        f"Date : {date}  Journée de travail : 09:00–18:00  Fenêtre active : {span}\n"
        f"Activités : {len(events)} au total ({n_jira} Jira, {n_gitlab} GitLab, {n_outlook} Outlook)\n"
        f"Temps tracé : {total_min}min\n\n"
        "Écris exactement UNE phrase EN FRANÇAIS commençant par 'Note :' qui résume sur quoi cet ingénieur "
        "s'est concentré aujourd'hui. Mentionne l'activité la plus significative ou le créneau non tracé. 25 mots maximum."
    )

    for chunk in ollama.chat(
        model=_MODEL,
        messages=[
            {
                "role": "system",
                "content": (
                    "Tu écris une seule phrase 'Note :' en français qui résume la journée de travail d'un ingénieur. "
                    "Sois précis, factuel et concis."
                ),
            },
            {"role": "user", "content": note_prompt},
        ],
        stream=True,
    ):
        content = chunk.get("message", {}).get("content", "")
        if content:
            yield content
