"""
Build a structured day timeline for the AI calendar UI.

Logic:
- Workday window: 09:00–18:00 (configurable via env).
- Real traces (Jira / GitLab / Outlook) appear at exact HH:MM.
- Gaps without traces are explicit (idle or inferred work before a commit).
"""
from __future__ import annotations

import datetime
import os
import re
from typing import Any

WORK_START_MIN = int(os.getenv("WORKDAY_START_HOUR", "9")) * 60
WORK_END_MIN = int(os.getenv("WORKDAY_END_HOUR", "18")) * 60
GAP_IDLE_MIN = int(os.getenv("TIMELINE_IDLE_GAP_MIN", "30"))
GAP_PREDICT_MIN = int(os.getenv("TIMELINE_PREDICT_GAP_MIN", "15"))
LUNCH_START_MIN = 12 * 60
LUNCH_END_MIN = 13 * 60 + 30


_JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
_MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"]


# Convertit un timestamp ISO ("...THH:MM...") en minutes depuis minuit.
def _to_min(iso: str) -> int | None:
    try:
        if len(iso) >= 16:
            return int(iso[11:13]) * 60 + int(iso[14:16])
    except (ValueError, IndexError):
        pass
    return None


# Formate des minutes depuis minuit en heure "HH:MM".
def _fmt_time(m: int) -> str:
    return f"{m // 60:02d}:{m % 60:02d}"


# Formate une durée en minutes en texte lisible ("1h 30min").
def _fmt_duration(total_min: int) -> str:
    if total_min >= 60:
        h, rest = total_min // 60, total_min % 60
        return f"{h}h {rest}min" if rest else f"{h}h"
    return f"{total_min}min"


# Extrait clé de ticket, résumé et action (badge) depuis le titre brut d'un événement Jira
# via une regex (ex: "Created Task: KAN-11 — testing 4 (Created task 'testing 4')").
def _parse_jira_event(e: dict[str, Any]) -> dict[str, str]:
    title = e.get("title") or ""
    # Created Task: KAN-11 — testing 4 (Created task 'testing 4')
    m = re.match(
        r"^(?P<action>[^:]+):\s*(?P<key>[A-Z]+-\d+)\s*(?:—\s*(?P<summary>[^()]+))?\s*(?:\((?P<details>.*)\))?$",
        title.strip(),
    )
    if m:
        return {
            "badge": m.group("action").strip(),
            "issue_key": m.group("key"),
            "issue_summary": (m.group("summary") or "").strip(),
            "description": (m.group("details") or title).strip(),
        }
    return {
        "badge": e.get("activity_type") or "Jira",
        "issue_key": "",
        "issue_summary": title,
        "description": title,
    }


def _gap_ctx(evt: dict[str, Any] | None) -> dict[str, str]:
    """Extract source, title, badge, issue_key, summary from any event."""
    if evt is None:
        return {"src": "", "title": "", "badge": "", "key": "", "summary": ""}
    src = (evt.get("source") or "").lower()
    title = evt.get("title") or ""
    parsed = _parse_jira_event(evt) if src == "jira" else {}
    return {
        "src":     src,
        "title":   title,
        "badge":   (parsed.get("badge") or evt.get("activity_type") or "").lower(),
        "key":     parsed.get("issue_key") or "",
        "summary": parsed.get("issue_summary") or title,
    }


# Moteur de règles heuristiques (sans IA) qui prédit le libellé d'un créneau sans trace,
# en chaînant des cas spécifiques (déjeuner, démarrage matinal, avant/après commit ou réunion, etc.).
def _predict_gap_label(
    start_min: int,
    end_min: int,
    next_evt: dict[str, Any] | None,
    prev_evt: dict[str, Any] | None,
) -> tuple[str, str, str]:
    """
    Infer what the employee was likely doing during a gap.
    Uses both the previous and next trace for context.
    Never returns a raw "no trace" message — always a meaningful prediction.
    Returns (kind, badge, description).
    """
    duration = end_min - start_min
    p = _gap_ctx(prev_evt)
    n = _gap_ctx(next_evt)

    # ── Pause déjeuner (12:00–13:30) ─────────────────────────────────────────
    if start_min >= LUNCH_START_MIN and end_min <= LUNCH_END_MIN:
        return (
            "predicted",
            "Pause déjeuner",
            f"Pause déjeuner — de {_fmt_time(start_min)} à {_fmt_time(end_min)}.",
        )

    # ── Morning startup (09:00–09:30, no previous trace) ─────────────────────
    if start_min <= WORK_START_MIN + 30 and not p["src"]:
        if n["src"] == "outlook":
            hint = f" avant de participer à la réunion : \"{n['title'][:60]}\""
        elif n["src"] == "jira" and n["key"]:
            hint = f" avant de commencer à travailler sur {n['key']}"
        elif n["src"] == "gitlab":
            hint = " avant de commencer à coder"
        else:
            hint = " et revue des tâches de la journée"
        return (
            "predicted",
            "Démarrage de la journée",
            f"Probablement en train de consulter ses e-mails et messages ou de planifier{hint} ({_fmt_time(start_min)}–{_fmt_time(end_min)}).",
        )

    # ── Gap AFTER an In Progress Jira task ───────────────────────────────────
    if p["src"] == "jira" and any(k in p["badge"] for k in ("progress", "started", "in progress", "doing")):
        task_ref = f"{p['key']} — {p['summary'][:55]}" if p["key"] else p["summary"][:60]
        if n["src"] == "gitlab":
            return (
                "predicted",
                "Travail concentré",
                f"Probablement en train d'implémenter ou de tester {task_ref} avant de pousser un commit sur GitLab.",
            )
        if n["src"] == "jira" and n["key"] and n["key"] != p["key"]:
            return (
                "predicted",
                "Travail concentré",
                f"Probablement en train de terminer {task_ref} avant de passer à {n['key']}.",
            )
        if n["src"] == "outlook":
            return (
                "predicted",
                "Travail concentré",
                f"Probablement en train de travailler sur {task_ref} avant la réunion : \"{n['title'][:50]}\".",
            )
        return (
            "predicted",
            "Travail concentré",
            f"Probablement en train de travailler sur la tâche en cours {task_ref} — aucun commit ni changement de statut sur cette période.",
        )

    # ── Gap AFTER a Completed Jira task ──────────────────────────────────────
    if p["src"] == "jira" and any(k in p["badge"] for k in ("completed", "done", "closed", "resolved")):
        task_ref = f"{p['key']} — {p['summary'][:55]}" if p["key"] else p["summary"][:60]
        if n["src"] == "jira" and n["key"]:
            return (
                "predicted",
                "Revue post-tâche",
                f"Probablement en train de relire ou documenter le travail terminé sur {task_ref}, puis de passer à {n['key']}.",
            )
        if n["src"] == "gitlab":
            return (
                "predicted",
                "Revue post-tâche",
                f"Probablement en train de relire le travail terminé sur {task_ref} et de préparer des modifications de code.",
            )
        if n["src"] == "outlook":
            return (
                "predicted",
                "Revue post-tâche",
                f"Probablement en train de mettre à jour les notes ou la passation de {task_ref} avant la réunion.",
            )
        return (
            "predicted",
            "Revue post-tâche",
            f"Probablement en train de relire {task_ref}, de mettre à jour la documentation ou de communiquer les résultats.",
        )

    # ── Gap BEFORE a GitLab commit ────────────────────────────────────────────
    if n["src"] == "gitlab":
        commit_ref = n["title"][:70] + ("…" if len(n["title"]) > 70 else "")
        if p["src"] == "jira" and p["key"]:
            return (
                "predicted",
                "Travail concentré",
                f"Probablement en train d'écrire ou de tester du code pour {p['key']} avant le commit : \"{commit_ref}\".",
            )
        return (
            "predicted",
            "Travail concentré",
            f"Probablement en train d'écrire ou de tester du code avant le commit : \"{commit_ref}\".",
        )

    # ── Gap AFTER a GitLab commit ─────────────────────────────────────────────
    if p["src"] == "gitlab":
        commit_ref = p["title"][:60] + ("…" if len(p["title"]) > 60 else "")
        if n["src"] == "jira" and n["key"]:
            return (
                "predicted",
                "Revue post-commit",
                f"Probablement en train de lancer des tests et de suivre le pipeline CI/CD après le commit, puis de passer à {n['key']}.",
            )
        if n["src"] == "outlook":
            return (
                "predicted",
                "Revue post-commit",
                f"Probablement en train de vérifier les résultats du commit \"{commit_ref}\" avant la réunion.",
            )
        return (
            "predicted",
            "Revue post-commit",
            f"Probablement en train de suivre le pipeline, de vérifier les résultats ou de corriger des problèmes après : \"{commit_ref}\".",
        )

    # ── Gap BEFORE a meeting ──────────────────────────────────────────────────
    if n["src"] == "outlook":
        meeting_ref = n["title"][:70] + ("…" if len(n["title"]) > 70 else "")
        return (
            "predicted",
            "Préparation de réunion",
            f"Probablement en train de préparer la prochaine réunion : \"{meeting_ref}\" ({_fmt_time(end_min)}).",
        )

    # ── Gap AFTER a meeting ───────────────────────────────────────────────────
    if p["src"] == "outlook":
        meeting_ref = p["title"][:60] + ("…" if len(p["title"]) > 60 else "")
        if n["src"] == "jira" and n["key"]:
            return (
                "predicted",
                "Suivi",
                f"Probablement en train de traiter les actions de suivi de \"{meeting_ref}\", puis de commencer {n['key']}.",
            )
        return (
            "predicted",
            "Suivi",
            f"Probablement en train de traiter les actions, notes ou décisions de la réunion : \"{meeting_ref}\".",
        )

    # ── End of workday (no next trace) ───────────────────────────────────────
    if not n["src"]:
        if p["src"] == "jira" and p["key"]:
            return (
                "predicted",
                "Fin de journée",
                f"Probablement en train de finaliser {p['key']}, de faire le bilan de la journée et de préparer les tâches de demain ({_fmt_time(start_min)}–{_fmt_time(end_min)}).",
            )
        if p["src"] == "gitlab":
            return (
                "predicted",
                "Fin de journée",
                f"Probablement en train de suivre les résultats du pipeline après les commits, puis de terminer la journée ({_fmt_time(start_min)}–{_fmt_time(end_min)}).",
            )
        return (
            "predicted",
            "Fin de journée",
            f"Probablement en train de relire le travail de la journée, de traiter des échanges asynchrones ou de préparer demain ({_fmt_time(start_min)}–{_fmt_time(end_min)}).",
        )

    # ── Fallback: generic but still meaningful ────────────────────────────────
    return (
        "predicted",
        "Travail hors outils",
        f"Probablement en appel, en séance de travail ou sur une tâche non captée par les outils connectés ({_fmt_time(start_min)}–{_fmt_time(end_min)}, {duration} min).",
    )


def _gap_entries(
    start_min: int,
    end_min: int,
    next_evt: dict[str, Any] | None,
    prev_evt: dict[str, Any] | None,
    min_len: int,
) -> list[dict[str, Any]]:
    """Découpe un créneau sans trace aux bornes de la pause déjeuner (12:00–13:30)."""
    if start_min == LUNCH_START_MIN + 1:  # curseur avancé d'1 min après une trace à 12:00
        start_min = LUNCH_START_MIN
    cuts = [start_min]
    for b in (LUNCH_START_MIN, LUNCH_END_MIN):
        if start_min < b < end_min:
            cuts.append(b)
    cuts.append(end_min)
    out: list[dict[str, Any]] = []
    for a, b in zip(cuts, cuts[1:]):
        is_lunch = a >= LUNCH_START_MIN and b <= LUNCH_END_MIN
        if b - a < (1 if is_lunch else min_len):
            continue
        kind, badge, desc = _predict_gap_label(a, b, next_evt, prev_evt)
        out.append(
            {
                "kind": kind,
                "time": _fmt_time(a),
                "end_time": _fmt_time(b),
                "duration_minutes": b - a,
                "source": None,
                "badge": badge,
                "title": desc,
                "description": desc,
                "issue_key": None,
                "project_key": None,
            }
        )
    return out


# Point d'entrée principal : construit la timeline JSON complète d'une journée en combinant
# les événements réels (Jira/GitLab/Outlook) et les créneaux prédits par _predict_gap_label.
# Consommée par le frontend AI Calendar (via le routeur backend/app/routers/ai_calendar.py).
def build_day_timeline(date: str, events: list[dict[str, Any]]) -> dict[str, Any]:
    """Return JSON timeline for one day (activities + gaps)."""
    timed: list[tuple[int, dict[str, Any]]] = []
    for e in events:
        t = _to_min(e.get("start", ""))
        if t is not None and WORK_START_MIN <= t <= WORK_END_MIN:
            timed.append((t, e))
    timed.sort(key=lambda x: x[0])

    entries: list[dict[str, Any]] = []
    tracked_min = 0

    cursor = WORK_START_MIN
    prev_evt: dict[str, Any] | None = None

    for t, e in timed:
        gap = t - cursor
        if gap >= GAP_PREDICT_MIN or (cursor < LUNCH_END_MIN and t > LUNCH_START_MIN and gap > 0):
            entries.extend(_gap_entries(cursor, t, e, prev_evt, GAP_PREDICT_MIN))

        src = (e.get("source") or "unknown").lower()
        dur = max(1, int(e.get("duration_minutes") or 15))
        tracked_min += dur

        if src == "jira":
            parsed = _parse_jira_event(e)
            issue_key = parsed["issue_key"]
            project_key = issue_key.split("-")[0] if issue_key else "KAN"
            headline = f"{parsed['badge']}: {issue_key}"
            if parsed["issue_summary"]:
                headline += f" — {parsed['issue_summary']}"
            entries.append(
                {
                    "kind": "activity",
                    "time": _fmt_time(t),
                    "end_time": _fmt_time(min(t + dur, WORK_END_MIN)),
                    "duration_minutes": dur,
                    "source": "jira",
                    "badge": parsed["badge"],
                    "title": headline,
                    "description": parsed["description"],
                    "issue_key": issue_key,
                    "project_key": project_key,
                }
            )
        elif src == "gitlab":
            msg = (e.get("title") or e.get("activity_type") or "commit").strip()
            project = e.get("project") or ""
            entries.append(
                {
                    "kind": "activity",
                    "time": _fmt_time(t),
                    "end_time": _fmt_time(min(t + dur, WORK_END_MIN)),
                    "duration_minutes": dur,
                    "source": "gitlab",
                    "badge": "commit",
                    "title": msg,
                    "description": msg,
                    "issue_key": None,
                    "project_key": project,
                }
            )
        else:
            subj = e.get("title") or "Réunion"
            entries.append(
                {
                    "kind": "activity",
                    "time": _fmt_time(t),
                    "end_time": _fmt_time(min(t + dur, WORK_END_MIN)),
                    "duration_minutes": dur,
                    "source": src,
                    "badge": e.get("activity_type") or "réunion",
                    "title": subj,
                    "description": subj,
                    "issue_key": None,
                    "project_key": None,
                }
            )

        # Le curseur avance jusqu'à la fin de l'activité (réunion, tâche) : le créneau
        # inféré par l'IA ne commence qu'après sa durée réelle.
        cursor = max(cursor, t + max(1, dur))
        prev_evt = e

    if WORK_END_MIN - cursor >= GAP_IDLE_MIN:
        entries.extend(_gap_entries(cursor, WORK_END_MIN, None, prev_evt, GAP_IDLE_MIN))

    if not timed:
        entries.append(
            {
                "kind": "idle",
                "time": _fmt_time(WORK_START_MIN),
                "end_time": _fmt_time(WORK_END_MIN),
                "duration_minutes": WORK_END_MIN - WORK_START_MIN,
                "source": None,
                "badge": "Aucune activité",
                "title": "Aucune trace enregistrée pour cette journée de travail.",
                "description": (
                    "Aucune activité Jira, GitLab ou Outlook entre 09:00 et 18:00."
                ),
                "issue_key": None,
                "project_key": None,
            }
        )

    activity_count = sum(1 for x in entries if x["kind"] == "activity")
    try:
        dt = datetime.date.fromisoformat(date)
        weekday_label = f"{_JOURS[dt.weekday()]} {dt.day} {_MOIS[dt.month - 1]}"
    except ValueError:
        weekday_label = date

    first_trace = _fmt_time(timed[0][0]) if timed else None
    last_trace = _fmt_time(timed[-1][0]) if timed else None

    return {
        "date": date,
        "weekday_label": weekday_label,
        "work_window": {
            "start": _fmt_time(WORK_START_MIN),
            "end": _fmt_time(WORK_END_MIN),
        },
        "summary": {
            "activity_count": activity_count,
            "timeline_entries": len(entries),
            "tracked_minutes": tracked_min,
            "display": f"{activity_count} activité{'s' if activity_count > 1 else ''} · {_fmt_duration(tracked_min)}",
            "first_trace_time": first_trace,
            "last_trace_time": last_trace,
        },
        "timeline": entries,
    }
