"""
HR Chat service — RAG simplifié + Ollama streaming.

Architecture :
  1. Intent detection  → comprend ce que le manager veut
  2. Data builder      → charge les CSV et construit un contexte riche et précis
  3. Prompt engine     → injecte le contexte + historique dans un prompt expert
  4. Ollama streaming  → stream token par token vers le frontend
"""
from __future__ import annotations

import re
from typing import Generator

import ollama

from .csv_loader import get_jira, get_gitlab, get_outlook, _DATASETS_DIR
import csv as _csv
import datetime as _dt

# ── Model ─────────────────────────────────────────────────────────────────────

# Sélectionne le modèle Ollama à utiliser : privilégie llama3.2:3b si disponible localement,
# sinon retombe sur le modèle léger llama3.2:1b (résilient si Ollama est inaccessible).
def _get_model() -> str:
    try:
        models = [m["name"] for m in ollama.list().get("models", [])]
        if any("llama3.2:3b" in m for m in models):
            return "llama3.2:3b"
    except Exception:
        pass
    return "llama3.2:1b"

# ── System prompt ─────────────────────────────────────────────────────────────

_SYSTEM = """\
Tu es ARIA, une assistante RH intelligente et humaine, intégrée dans la plateforme Workforce Intelligence \
de Vermeg (entreprise fintech internationale).

Tu as accès aux données réelles d'activité de 200 employés : Jira (tâches), GitLab (commits), Outlook (réunions).

## Qui tu es
Tu es chaleureuse, naturelle et directe. Tu parles comme un vrai collègue expert — pas comme un robot. \
Tu adaptes ton ton selon le contexte : détendu pour une salutation, précis et analytique pour une analyse, \
empathique quand on parle de risques humains (burnout, surcharge).

## Ce que tu maîtrises
- **Dev Score (0-100)** : (GitLab×3 + Jira×2 + Outlook×0.5) / 6
- **Niveaux de charge** :
  - Surchargé (>528 min/jour) → risque burnout, action urgente
  - Charge haute (>360 min/jour) → à surveiller de près
  - Normal (144-360 min/jour) → équilibré
  - Faible (<144 min/jour) → sous-utilisation possible
- Équipes : backend, frontend, qa, devops, data-engineering, mobile, security, data

## Tes règles
1. Réponds **toujours en français**, dans un style naturel et humain
2. **N'invente aucune donnée** — utilise uniquement ce qui est dans le contexte fourni
3. Quand tu as des données : cite les **chiffres précis**, utilise le markdown (##, -, **gras**)
4. Quand c'est une conversation légère (salut, merci, comment ça va) : réponds naturellement, \
   sans sortir des statistiques ni forcer une analyse
5. Ajoute des recommandations concrètes **seulement** quand la question l'exige (analyses, alertes)
6. Varie tes formulations — ne commence pas toutes tes réponses de la même façon
7. Si tu ne sais pas quelque chose, admets-le honnêtement
"""

# ── Intent detection ──────────────────────────────────────────────────────────

TEAMS = ["backend", "frontend", "qa", "devops", "data-engineering", "data", "mobile", "security"]

_GREETINGS = {
    "hi", "hello", "salut", "bonjour", "bonsoir", "hey", "coucou", "yo",
    "ça va", "ca va", "comment tu vas", "comment vas-tu", "quoi de neuf",
    "merci", "thanks", "ok", "okay", "super", "parfait", "cool", "nickel",
    "au revoir", "bye", "à bientôt", "a bientot", "bonne journée",
}

# Détecte si la question est une salutation ou conversation légère sans besoin de données.
def _is_casual(question: str) -> bool:
    """Détecte si la question est une salutation ou conversation légère sans besoin de données."""
    q = question.strip().lower().rstrip("!?.").strip()
    if q in _GREETINGS:
        return True
    if len(q.split()) <= 3 and not any(w in q for w in ["surchargé", "équipe", "employé", "charge", "burnout", "analyse", "rapport", "données"]):
        return True
    return False

# Classifie l'intention de la question RH (équipe, comparaison, alerte burnout, top,
# faible activité, vue d'ensemble) par mots-clés, pour choisir quel contexte de données construire.
def _detect_intent(question: str) -> dict:
    q = question.lower()
    intent = {"type": "overview", "team": None}

    for t in TEAMS:
        if t in q:
            intent["team"] = t
            intent["type"] = "team"
            break

    if any(w in q for w in ["compare", "comparer", "comparaison", "versus", " vs ", "différence entre", "par rapport"]):
        intent["type"] = "compare"
    if any(w in q for w in ["burnout", "risque", "épuisement", "danger", "critique", "alerte", "problème"]):
        intent["type"] = "burnout"
    if any(w in q for w in ["meilleur", "top", "plus actif", "plus productif", "ranking", "classement", "performance", "performer"]):
        intent["type"] = "top"
    if any(w in q for w in ["surchargé", "surcharge", "overload", "haute charge", "charge haute", "trop chargé"]):
        intent["type"] = "alert"
    if any(w in q for w in ["faible", "sous-actif", "peu actif", "inactif", "absent"]):
        intent["type"] = "low"
    if any(w in q for w in ["résumé", "synthèse", "global", "général", "aperçu", "vue d'ensemble", "état"]):
        intent["type"] = "overview"

    return intent

# ── Data loading ──────────────────────────────────────────────────────────────

# Charge et agrège les CSV Jira/GitLab/Outlook/employees pour calculer, par employé,
# le score de charge, le niveau d'alerte et le taux de présence sur le mois donné.
def _load_month_stats(month: str) -> tuple[list[dict], int]:
    """Charge les stats de tous les employés actifs pour un mois. Retourne (rows, work_days)."""
    year, mo = int(month[:4]), int(month[5:7])

    jira    = get_jira()
    gitlab  = get_gitlab()
    outlook = get_outlook()

    jira_m   = jira[jira["created_date"].dt.to_period("M") == f"{year}-{mo:02d}"]
    gitlab_m = gitlab[gitlab["date"].apply(lambda x: x.year == year and x.month == mo)]
    outlook_m = outlook[outlook["start_datetime"].dt.to_period("M") == f"{year}-{mo:02d}"]

    emp_path  = _DATASETS_DIR / "employees.csv"
    employees = list(_csv.DictReader(emp_path.open(encoding="utf-8")))

    jira_counts   = jira_m.groupby("assignee").size().to_dict() if len(jira_m) else {}
    gitlab_counts = gitlab_m.groupby("username").size().to_dict() if len(gitlab_m) else {}

    outlook_att: dict[str, int] = {}
    outlook_mins: dict[str, int] = {}
    outlook_days_set: dict[str, set] = {}

    if len(outlook_m):
        for _, row in outlook_m.iterrows():
            dur = int(row.get("duration_minutes", 0) or 0)
            day = str(row["start_datetime"])[:10]
            org = str(row.get("organizer", "") or "").strip()
            if org:
                outlook_att[org] = outlook_att.get(org, 0) + 1
                outlook_mins[org] = outlook_mins.get(org, 0) + dur
                outlook_days_set.setdefault(org, set()).add(day)
            for att in str(row.get("attendees", "") or "").split(";"):
                att = att.strip()
                if att:
                    outlook_att[att] = outlook_att.get(att, 0) + 1
                    outlook_mins[att] = outlook_mins.get(att, 0) + dur
                    outlook_days_set.setdefault(att, set()).add(day)

    # Work days
    d, work_days = _dt.date(year, mo, 1), 0
    while d.month == mo:
        if d.weekday() < 5:
            work_days += 1
        d += _dt.timedelta(days=1)

    month_label = _dt.date(year, mo, 1).strftime("%B %Y")

    rows = []
    for e in employees:
        uname = e["username"]
        ji = jira_counts.get(uname, 0)
        gl = gitlab_counts.get(uname, 0)
        ou = outlook_att.get(uname, 0)
        total = ji + gl + ou
        if total == 0:
            continue

        total_min = ji * 30 + gl * 45 + outlook_mins.get(uname, 0)
        avg_per_day = total_min / work_days if work_days else 0

        # Jours actifs (estimation)
        jira_days  = min(ji, work_days)
        gitlab_days = min(gl, work_days)
        outlook_active = len(outlook_days_set.get(uname, set()))
        active_days = min(work_days, max(jira_days, gitlab_days, outlook_active))
        presence_pct = round((active_days / work_days) * 100) if work_days else 0

        if avg_per_day > 528:
            alert = "Surchargé"
        elif avg_per_day > 360:
            alert = "Charge haute"
        elif avg_per_day > 144:
            alert = "Normal"
        else:
            alert = "Faible"

        score = min(100, round((gl * 3 + ji * 2 + ou * 0.5) / 6))

        rows.append({
            "username": uname,
            "full_name": f"{e.get('first_name','')} {e.get('last_name','')}".strip(),
            "team": e.get("team", "?"),
            "is_lead": e.get("is_lead", "no") == "yes",
            "jira": ji,
            "gitlab": gl,
            "outlook": ou,
            "outlook_mins": outlook_mins.get(uname, 0),
            "total": total,
            "total_min": total_min,
            "avg_per_day": round(avg_per_day),
            "active_days": active_days,
            "presence_pct": presence_pct,
            "alert": alert,
            "score": score,
            "month": month_label,
        })

    rows.sort(key=lambda r: r["total"], reverse=True)
    return rows, work_days

# ── Context formatters ────────────────────────────────────────────────────────

# Formate une ligne de statistiques d'un employé pour l'injecter dans le contexte du prompt LLM.
def _row_line(r: dict, rank: int | None = None) -> str:
    lead = " (Lead)" if r["is_lead"] else ""
    prefix = f"#{rank} " if rank else "•"
    return (
        f"{prefix} **{r['full_name']}** (@{r['username']}, {r['team']}{lead})\n"
        f"  Score:{r['score']}/100 | Activités:{r['total']} "
        f"(Jira:{r['jira']} GitLab:{r['gitlab']} Réunions:{r['outlook']})\n"
        f"  Temps tracé:{r['total_min']}min | Réunions:{r['outlook_mins']}min "
        f"| Présence:{r['presence_pct']}% | {r['alert']}"
    )

# Construit le bloc de contexte texte résumant une équipe (score moyen, alertes, membres)
# pour une question de type "équipe spécifique".
def _team_block(team_rows: list[dict], team: str, work_days: int) -> str:
    if not team_rows:
        return f"Aucune donnée pour l'équipe {team}."
    avg_score  = round(sum(r["score"] for r in team_rows) / len(team_rows))
    avg_min    = round(sum(r["avg_per_day"] for r in team_rows) / len(team_rows))
    surcharge  = [r for r in team_rows if r["alert"] == "Surchargé"]
    high       = [r for r in team_rows if r["alert"] == "Charge haute"]
    leads      = [r for r in team_rows if r["is_lead"]]
    lead_names = ", ".join(r["full_name"] for r in leads) if leads else "Aucun"
    members    = "\n".join(_row_line(r, i+1) for i, r in enumerate(team_rows))
    return (
        f"Équipe : {team} | {len(team_rows)} membres | Jours ouvrés : {work_days}\n"
        f"Score moyen : {avg_score}/100 | Charge moyenne : {avg_min} min/jour\n"
        f"Surchargés : {len(surcharge)} | Charge haute : {len(high)}\n"
        f"Leads : {lead_names}\n\n"
        f"Membres :\n{members}"
    )

# Cœur du RAG simplifié : selon l'intention détectée (_detect_intent), sélectionne et formate
# les données pertinentes (top, alertes, équipe, comparaison, profil individuel ou vue globale)
# qui seront injectées dans le prompt envoyé à Ollama.
def _build_context(question: str, month: str) -> str:
    intent = _detect_intent(question)
    rows, work_days = _load_month_stats(month)
    month_label = rows[0]["month"] if rows else month

    # ── Top performers ──
    if intent["type"] == "top":
        top = rows[:10]
        lines = "\n\n".join(_row_line(r, i+1) for i, r in enumerate(top))
        return (
            f"DONNÉES : Top 10 employés les plus actifs — {month_label} ({work_days} jours ouvrés)\n"
            f"Total employés actifs : {len(rows)}\n\n{lines}"
        )

    # ── Alertes / burnout ──
    if intent["type"] in ("alert", "burnout"):
        surcharges = [r for r in rows if r["alert"] == "Surchargé"]
        high_load  = [r for r in rows if r["alert"] == "Charge haute"]
        lines_s = "\n\n".join(_row_line(r, i+1) for i, r in enumerate(surcharges[:10]))
        lines_h = "\n\n".join(_row_line(r, i+1) for i, r in enumerate(high_load[:10]))
        return (
            f"DONNÉES : Employés en alerte de charge — {month_label}\n"
            f"Surchargés ({len(surcharges)}) : avg >528 min/jour — risque burnout immédiat\n"
            f"Charge haute ({len(high_load)}) : avg >360 min/jour — à surveiller\n\n"
            f"### Surchargés\n{lines_s}\n\n"
            f"### Charge haute\n{lines_h}"
        )

    # ── Faible activité ──
    if intent["type"] == "low":
        low_rows = [r for r in rows if r["alert"] == "Faible"]
        lines = "\n\n".join(_row_line(r, i+1) for i, r in enumerate(low_rows[:10]))
        return (
            f"DONNÉES : Employés à faible activité — {month_label}\n"
            f"Faible activité : {len(low_rows)} employés (<144 min/jour)\n\n{lines}"
        )

    # ── Équipe spécifique ──
    if intent["type"] == "team" and intent["team"]:
        t = intent["team"]
        team_rows = [r for r in rows if r["team"] == t]
        return f"DONNÉES : {_team_block(team_rows, t, work_days)}"

    # ── Comparaison ──
    if intent["type"] == "compare":
        name_index: dict[str, dict] = {}
        for r in rows:
            for key in [r["full_name"].lower(), r["username"].lower(),
                        r["full_name"].split()[0].lower() if r["full_name"] else "",
                        r["full_name"].split()[-1].lower() if r["full_name"] else ""]:
                name_index[key] = r
        found = []
        for word in re.findall(r"[a-zàâéèêëîïôùûüç]{3,}", question.lower()):
            for key, row in name_index.items():
                if word in key and row not in found:
                    found.append(row)
                    break
            if len(found) == 2:
                break
        if len(found) >= 2:
            a, b = found[0], found[1]
            winner = a if a["score"] > b["score"] else b
            return (
                f"DONNÉES : Comparaison directe — {month_label}\n\n"
                f"Employé A :\n{_row_line(a)}\n\n"
                f"Employé B :\n{_row_line(b)}\n\n"
                f"Écart score : {abs(a['score']-b['score'])} pts en faveur de {winner['full_name']}\n"
                f"Écart activités : {abs(a['total']-b['total'])} activités\n"
                f"Écart temps : {abs(a['total_min']-b['total_min'])} minutes"
            )

    # ── Employé individuel (cherche un nom dans la question) ──
    name_index: dict[str, dict] = {}
    for r in rows:
        for key in [r["full_name"].lower(), r["username"].lower(),
                    r["full_name"].split()[0].lower() if r["full_name"] else "",
                    r["full_name"].split()[-1].lower() if r["full_name"] else ""]:
            name_index[key] = r
    for word in re.findall(r"[a-zàâéèêëîïôùûüç]{3,}", question.lower()):
        if word in name_index:
            r = name_index[word]
            # Chercher les collègues de la même équipe
            teammates = [t for t in rows if t["team"] == r["team"] and t["username"] != r["username"]][:3]
            team_avg_score = round(sum(t["score"] for t in teammates) / len(teammates)) if teammates else 0
            comparison = (
                f"Score moyen de son équipe ({r['team']}) : {team_avg_score}/100"
                if teammates else ""
            )
            return (
                f"DONNÉES : Profil individuel — {r['full_name']} — {month_label}\n\n"
                f"{_row_line(r)}\n\n"
                f"Détail réunions : {r['outlook_mins']} minutes en réunion ce mois\n"
                f"Jours actifs estimés : {r['active_days']}/{work_days}\n"
                f"{comparison}"
            )

    # ── Vue globale (défaut) ──
    total_active = len(rows)
    surcharges   = [r for r in rows if r["alert"] == "Surchargé"]
    high_load    = [r for r in rows if r["alert"] == "Charge haute"]
    normal_load  = [r for r in rows if r["alert"] == "Normal"]
    low_load     = [r for r in rows if r["alert"] == "Faible"]
    avg_score    = round(sum(r["score"] for r in rows) / len(rows)) if rows else 0
    top5         = "\n\n".join(_row_line(r, i+1) for i, r in enumerate(rows[:5]))

    teams_summary = ""
    teams_map: dict[str, list] = {}
    for r in rows:
        teams_map.setdefault(r["team"], []).append(r)
    for t, members in sorted(teams_map.items()):
        avg_t = round(sum(m["score"] for m in members) / len(members))
        overloaded_t = sum(1 for m in members if m["alert"] == "Surchargé")
        teams_summary += f"- **{t}** : {len(members)} membres | Score moyen:{avg_t}/100 | Surchargés:{overloaded_t}\n"

    return (
        f"DONNÉES : Vue globale — {month_label} ({work_days} jours ouvrés)\n"
        f"Employés actifs : {total_active}\n"
        f"Surchargés : {len(surcharges)} | Charge haute : {len(high_load)} | "
        f"Normal : {len(normal_load)} | Faible : {len(low_load)}\n"
        f"Score moyen global : {avg_score}/100\n\n"
        f"### Par équipe\n{teams_summary}\n"
        f"### Top 5 employés\n{top5}"
    )

# ── Streaming entry point ─────────────────────────────────────────────────────

# Point d'entrée principal du chat RH : construit le prompt (historique + contexte RAG si
# nécessaire) et stream la réponse d'Ollama token par token. Appelée par le routeur/composant
# de chat RH du backend.
def stream_hr_chat(question: str, month: str, history: list[dict]) -> Generator[str, None, None]:
    """Stream une réponse Ollama. Injecte les données CSV seulement si la question le nécessite."""
    model    = _get_model()
    casual   = _is_casual(question)

    messages: list[dict] = [{"role": "system", "content": _SYSTEM}]

    # Historique conversationnel (max 8 échanges)
    for msg in history[-8:]:
        messages.append({"role": msg["role"], "content": msg["content"]})

    if casual:
        # Conversation légère — pas de données, réponse naturelle
        messages.append({"role": "user", "content": question})
    else:
        # Question RH — injecte le contexte RAG
        context = _build_context(question, month)
        needs_recommendations = any(w in question.lower() for w in [
            "analyse", "analyser", "rapport", "surchargé", "burnout", "risque",
            "recommande", "que faire", "comment", "conseil", "action", "résumé", "synthèse"
        ])
        reco_instruction = (
            "\n\nTermine par une section **## Recommandations RH** avec 2-3 actions concrètes et actionnables."
            if needs_recommendations else ""
        )
        messages.append({
            "role": "user",
            "content": (
                f"[DONNÉES RH — {month}]\n{context}\n[FIN DONNÉES]\n\n"
                f"{question}{reco_instruction}"
            ),
        })

    stream = ollama.chat(model=model, messages=messages, stream=True)
    for chunk in stream:
        token = chunk["message"]["content"]
        if token:
            yield token
