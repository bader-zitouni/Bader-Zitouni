"""
HR Analytics endpoints: team dashboard, heatmap, alerts.
"""
from __future__ import annotations
import datetime as _dt
import csv as _csv

from fastapi import APIRouter
from ..services.csv_loader import get_jira, get_gitlab, get_outlook, _DATASETS_DIR

router = APIRouter()


# ── Shared helpers ─────────────────────────────────────────────────────────────

# Compte le nombre de jours ouvrés (lundi-vendredi) d'un mois donné
def _work_days(year: int, month: int) -> int:
    d, count = _dt.date(year, month, 1), 0
    while d.month == month:
        if d.weekday() < 5:
            count += 1
        d += _dt.timedelta(days=1)
    return count


# Agrège, pour un mois donné, les compteurs d'activité par employé (Jira, GitLab, Outlook)
# à partir des CSV chargés via services/csv_loader.py. Retourne (jira, gitlab, outlook_participations,
# outlook_minutes, outlook_jours_actifs, jours_ouvrés). Utilisé par le dashboard équipe et les alertes RH.
def _month_emp_stats(year: int, month: int) -> tuple[dict, dict, dict, dict, dict, int]:
    jira    = get_jira()
    gitlab  = get_gitlab()
    outlook = get_outlook()

    jira_m    = jira[jira["created_date"].dt.to_period("M") == f"{year}-{month:02d}"]
    gitlab_m  = gitlab[gitlab["date"].apply(lambda x: x.year == year and x.month == month)]
    outlook_m = outlook[outlook["start_datetime"].dt.to_period("M") == f"{year}-{month:02d}"]

    wdays      = _work_days(year, month)
    jira_c     = jira_m.groupby("assignee").size().to_dict() if len(jira_m) else {}
    gitlab_c   = gitlab_m.groupby("username").size().to_dict() if len(gitlab_m) else {}
    out_att: dict[str, int]  = {}
    out_mins: dict[str, int] = {}
    out_days: dict[str, set] = {}

    if len(outlook_m):
        for _, row in outlook_m.iterrows():
            dur = int(row.get("duration_minutes", 0) or 0)
            day = str(row["start_datetime"])[:10]
            org = str(row.get("organizer", "") or "").strip()
            if org:
                out_att[org]  = out_att.get(org, 0) + 1
                out_mins[org] = out_mins.get(org, 0) + dur
                out_days.setdefault(org, set()).add(day)
            for att in str(row.get("attendees", "") or "").split(";"):
                att = att.strip()
                if att:
                    out_att[att]  = out_att.get(att, 0) + 1
                    out_mins[att] = out_mins.get(att, 0) + dur
                    out_days.setdefault(att, set()).add(day)

    return jira_c, gitlab_c, out_att, out_mins, out_days, wdays


# Calcule un score de productivité pondéré (0-100) à partir des volumes GitLab/Jira/Outlook
def _score(gl: int, ji: int, ou: int) -> int:
    return min(100, round((gl * 3 + ji * 2 + ou * 0.5) / 6))


# Détermine le niveau d'alerte de charge (overloaded/high/normal/low) selon les minutes moyennes/jour
def _alert_level(avg_min: float) -> str:
    if avg_min > 528: return "overloaded"
    if avg_min > 360: return "high"
    if avg_min > 144: return "normal"
    return "low"


# Charge la liste des employés depuis employees.csv, avec filtre optionnel par équipe
def _load_employees(team_filter: str | None = None) -> list[dict]:
    emp_path = _DATASETS_DIR / "employees.csv"
    rows = list(_csv.DictReader(emp_path.open(encoding="utf-8")))
    if team_filter:
        rows = [e for e in rows if e.get("team", "") == team_filter]
    return rows


# ── Team Dashboard ─────────────────────────────────────────────────────────────

# Endpoint GET /hr-analytics/team-dashboard - construit le tableau de bord par équipe (score moyen,
# tendance vs mois précédent, top performer, compteurs de surcharge) à partir des stats CSV du mois.
@router.get("/team-dashboard")
def get_team_dashboard(month: str = "2026-01") -> dict:
    yr, mo = int(month[:4]), int(month[5:7])
    prev_d  = _dt.date(yr, mo, 1) - _dt.timedelta(days=1)
    p_yr, p_mo = prev_d.year, prev_d.month
    prev_month  = f"{p_yr}-{p_mo:02d}"

    c_ji, c_gl, c_ou, c_om, c_od, wdays = _month_emp_stats(yr, mo)
    p_ji, p_gl, p_ou, p_om, p_od, _     = _month_emp_stats(p_yr, p_mo)

    employees = _load_employees()

    # Construit la liste des lignes employé (score, charge, alerte) pour une période donnée
    def _build(emp_list: list[dict], ji: dict, gl: dict, ou: dict, om: dict, od: dict, wd: int) -> list[dict]:
        result = []
        for e in emp_list:
            u = e["username"]
            j, g, o = ji.get(u, 0), gl.get(u, 0), ou.get(u, 0)
            total = j + g + o
            if total == 0:
                continue
            total_min = j * 30 + g * 45 + om.get(u, 0)
            avg = total_min / wd if wd else 0
            result.append({
                "username": u,
                "full_name": f"{e.get('first_name','')} {e.get('last_name','')}".strip(),
                "team": e.get("team", "?"),
                "is_lead": e.get("is_lead", "no") == "yes",
                "jira": j, "gitlab": g, "outlook": o, "total": total,
                "total_min": total_min, "avg_per_day": round(avg),
                "alert": _alert_level(avg),
                "score": _score(g, j, o),
                "active_days": len(od.get(u, set())) or min(total, wd),
            })
        return result

    curr_rows = _build(employees, c_ji, c_gl, c_ou, c_om, c_od, wdays)
    prev_rows = _build(employees, p_ji, p_gl, p_ou, p_om, p_od, _work_days(p_yr, p_mo))
    prev_map  = {r["username"]: r for r in prev_rows}

    teams: dict[str, list] = {}
    for r in curr_rows:
        teams.setdefault(r["team"], []).append(r)

    output = []
    for team_name, members in sorted(teams.items()):
        avg_score  = round(sum(m["score"] for m in members) / len(members))
        avg_min    = round(sum(m["avg_per_day"] for m in members) / len(members))
        top_perf   = max(members, key=lambda m: m["score"])
        leads      = [m for m in members if m["is_lead"]]
        overloaded = sum(1 for m in members if m["alert"] == "overloaded")
        high_load  = sum(1 for m in members if m["alert"] == "high")
        curr_total = sum(m["total"] for m in members)

        prev_members   = [prev_map[m["username"]] for m in members if m["username"] in prev_map]
        prev_score     = round(sum(m["score"] for m in prev_members) / len(prev_members)) if prev_members else avg_score
        prev_total_act = sum(m["total"] for m in prev_members)
        score_delta    = avg_score - prev_score
        trend = "up" if score_delta > 2 else "down" if score_delta < -2 else "stable"

        output.append({
            "team": team_name,
            "member_count": len(members),
            "avg_score": avg_score,
            "prev_avg_score": prev_score,
            "score_delta": score_delta,
            "trend": trend,
            "avg_min_per_day": avg_min,
            "overloaded_count": overloaded,
            "high_load_count": high_load,
            "total_activities": curr_total,
            "prev_total_activities": prev_total_act,
            "activity_delta": curr_total - prev_total_act,
            "top_performer": {
                "username": top_perf["username"],
                "full_name": top_perf["full_name"],
                "score": top_perf["score"],
            },
            "leads": [{"username": l["username"], "full_name": l["full_name"]} for l in leads],
            "work_days": wdays,
        })

    output.sort(key=lambda r: -r["avg_score"])
    return {"month": month, "prev_month": prev_month, "teams": output}


# ── Heatmap ───────────────────────────────────────────────────────────────────

# Endpoint GET /hr-analytics/heatmap - compte le nombre d'activités par jour sur une année
# (toutes sources confondues), pour alimenter la heatmap de fréquentation de l'UI RH.
@router.get("/heatmap")
def get_heatmap(year: int = 2025, team: str | None = None) -> dict:
    employees = _load_employees(team)
    emp_set   = {e["username"] for e in employees}

    jira   = get_jira()
    gitlab = get_gitlab()
    outlook = get_outlook()

    day_counts: dict[str, int] = {}

    for _, row in jira[jira["created_date"].dt.year == year].iterrows():
        if row.get("assignee", "") in emp_set:
            d = str(row["created_date"])[:10]
            day_counts[d] = day_counts.get(d, 0) + 1

    for _, row in gitlab[gitlab["date"].apply(lambda x: x.year == year)].iterrows():
        if row.get("username", "") in emp_set:
            d = str(row["date"])
            day_counts[d] = day_counts.get(d, 0) + 1

    for _, row in outlook[outlook["start_datetime"].dt.year == year].iterrows():
        org = str(row.get("organizer", "") or "").strip()
        if org in emp_set:
            d = str(row["start_datetime"])[:10]
            day_counts[d] = day_counts.get(d, 0) + 1
        for att in str(row.get("attendees", "") or "").split(";"):
            att = att.strip()
            if att in emp_set:
                d = str(row["start_datetime"])[:10]
                day_counts[d] = day_counts.get(d, 0) + 1

    all_teams = sorted({e.get("team", "") for e in _load_employees() if e.get("team", "")})
    return {"year": year, "team": team, "days": day_counts, "teams": all_teams}


# ── HR Alerts ─────────────────────────────────────────────────────────────────

def _all_months_emp_stats() -> tuple[dict, dict, dict, dict, dict, int]:
    """Aggregate stats across ALL months present in CSVs.
    Variante de _month_emp_stats() sans filtre de mois, utilisée quand period="all" dans /alerts."""
    jira   = get_jira()
    gitlab = get_gitlab()
    outlook = get_outlook()

    jira_c: dict[str, int]   = jira.groupby("assignee").size().to_dict() if len(jira) else {}
    gitlab_c: dict[str, int] = gitlab.groupby("username").size().to_dict() if len(gitlab) else {}
    out_att: dict[str, int]  = {}
    out_mins: dict[str, int] = {}
    out_days: dict[str, set] = {}

    if len(outlook):
        for _, row in outlook.iterrows():
            dur = int(row.get("duration_minutes", 0) or 0)
            day = str(row["start_datetime"])[:10]
            org = str(row.get("organizer", "") or "").strip()
            if org:
                out_att[org]  = out_att.get(org, 0) + 1
                out_mins[org] = out_mins.get(org, 0) + dur
                out_days.setdefault(org, set()).add(day)
            for att in str(row.get("attendees", "") or "").split(";"):
                att = att.strip()
                if att:
                    out_att[att]  = out_att.get(att, 0) + 1
                    out_mins[att] = out_mins.get(att, 0) + dur
                    out_days.setdefault(att, set()).add(day)

    # Count total work days across all months in data
    all_months: set[tuple[int, int]] = set()
    if len(jira):
        for p in jira["created_date"].dt.to_period("M").unique():
            all_months.add((p.year, p.month))
    if len(gitlab):
        for d in gitlab["date"].unique():
            all_months.add((d.year, d.month))
    if len(outlook):
        for p in outlook["start_datetime"].dt.to_period("M").unique():
            all_months.add((p.year, p.month))

    total_wdays = sum(_work_days(y, m) for y, m in all_months) if all_months else 1

    return jira_c, gitlab_c, out_att, out_mins, out_days, total_wdays


# Génère la liste des alertes RH (surcharge réunions, inactivité dev, réunionite, chute d'activité,
# déséquilibre dev/réunions) en comparant les stats du mois courant (c_*) et du mois précédent (p_*).
# Utilisée par l'endpoint GET /alerts ci-dessous ; chaque règle métier est commentée en ligne.
def _build_alerts(
    employees: list[dict],
    c_ji: dict, c_gl: dict, c_ou: dict, c_om: dict, c_od: dict, wdays: int,
    p_ji: dict, p_gl: dict, p_ou: dict,
) -> list[dict]:
    # Pre-compute team-level ou averages for relative comparisons
    team_ou: dict[str, list[int]] = {}
    for e in employees:
        u = e["username"]; t = e.get("team", "?")
        ou = c_ou.get(u, 0)
        if ou > 0:
            team_ou.setdefault(t, []).append(ou)
    team_ou_p75: dict[str, float] = {}
    for t, vals in team_ou.items():
        vals_sorted = sorted(vals)
        idx = int(len(vals_sorted) * 0.75)
        team_ou_p75[t] = vals_sorted[min(idx, len(vals_sorted) - 1)]

    alerts: list[dict] = []
    for e in employees:
        u    = e["username"]
        name = f"{e.get('first', e.get('first_name',''))} {e.get('last', e.get('last_name',''))}".strip()
        team = e.get("team", "?")

        ji, gl, ou = c_ji.get(u, 0), c_gl.get(u, 0), c_ou.get(u, 0)
        dev = ji + gl
        meeting_min = c_om.get(u, 0)
        if ou == 0 and dev == 0:
            continue

        score    = _score(gl, ji, ou)
        avg_meet = meeting_min / wdays if wdays else 0  # minutes de réunion par jour ouvré

        p_dev = p_ji.get(u, 0) + p_gl.get(u, 0)

        # ── 1. Surcharge réunions ──────────────────────────────────────────────
        # Employé dont la charge de réunions dépasse 2h45/jour ouvré (critique)
        # ou 2h/jour (élevé). Signal fort de burnout réunion.
        if avg_meet > 160:
            alerts.append({
                "id": f"surcharge-{u}", "severity": "critical", "type": "surcharge_reunions",
                "icon": "surcharge_reunions", "title": f"Surcharge réunions critique — {name}",
                "description": f"**{round(avg_meet)} min/jour** passées en réunions ({ou} meetings, {round(meeting_min/60)}h ce mois). Risque de burnout.",
                "employee": name, "team": team, "username": u, "score": score,
                "metric": round(avg_meet),
                "action": "Audit immédiat des réunions récurrentes. Déléguez les réunions non essentielles. Bloquez 2h de focus time quotidien.",
            })
        elif avg_meet > 110:
            alerts.append({
                "id": f"surcharge-{u}", "severity": "high", "type": "surcharge_reunions",
                "icon": "surcharge_reunions", "title": f"Surcharge réunions élevée — {name}",
                "description": f"**{round(avg_meet)} min/jour** en réunions ({ou} meetings, {round(meeting_min/60)}h ce mois). Plus de la moitié de la journée en réunions.",
                "employee": name, "team": team, "username": u, "score": score,
                "metric": round(avg_meet),
                "action": "Revoir la liste des réunions récurrentes. Introduire une règle de no-meeting sur certaines plages.",
            })

        # ── 2. Inactivité développeur ──────────────────────────────────────────
        # Employé présent en réunions (ou >= 20) mais AUCUNE contribution dev/ticket.
        # Signal : rôle mal défini, désengagement, ou bloqué par les réunions.
        if dev == 0 and ou >= 20:
            alerts.append({
                "id": f"inactif-{u}", "severity": "high", "type": "inactivite_dev",
                "icon": "inactivite_dev", "title": f"Inactivité dev — {name}",
                "description": f"**0 commit GitLab / 0 ticket Jira** ce mois malgré **{ou} réunions**. Aucune contribution mesurable.",
                "employee": name, "team": team, "username": u, "score": score,
                "metric": ou,
                "action": "Entretien individuel pour identifier les blocages. Vérifier si les outils sont bien configurés. Recadrer sur les objectifs de livraison.",
            })

        # ── 3. Réunionite (vraie définition) ──────────────────────────────────
        # Employé qui a PLUS de réunions que 75% de son équipe ET quasi-aucune
        # production dev. C'est ça la vraie réunionite : noyé dans les meetings
        # au détriment du travail concret.
        p75 = team_ou_p75.get(team, 999)
        if ou > p75 and dev <= 1 and ou >= 30:
            excess = round((ou / p75 - 1) * 100)
            alerts.append({
                "id": f"reunionite-{u}", "severity": "medium", "type": "reunionite",
                "icon": "reunionite", "title": f"Réunionite — {name}",
                "description": f"**{ou} réunions** ce mois (+{excess}% vs médiane équipe) pour seulement **{dev} contribution(s) dev**. Trop de réunions tuent la productivité.",
                "employee": name, "team": team, "username": u, "score": score,
                "metric": ou,
                "action": "Auditer les réunions récurrentes. Identifier lesquelles peuvent être remplacées par un email ou un async update. Bloquer du focus time.",
            })

        # ── 4. Chute d'activité dev ────────────────────────────────────────────
        # Dev qui avait de l'activité le mois précédent et qui a nettement chuté.
        # Signal : démotivation, surcharge, problème personnel ou blocage technique.
        if p_dev >= 3 and dev <= max(0, p_dev - 2):
            drop = p_dev - dev
            alerts.append({
                "id": f"chute-{u}", "severity": "medium", "type": "chute_dev",
                "icon": "chute_dev", "title": f"Chute d'activité dev — {name}",
                "description": f"Activité dev : **{p_dev} → {dev}** (-{drop} contributions vs mois précédent). Baisse significative.",
                "employee": name, "team": team, "username": u, "score": score,
                "metric": drop,
                "action": "Identifier les blocages : dépendances, revues en attente, ou problème de motivation. Check-in rapide recommandé.",
            })

        # ── 5. Déséquilibre dev/réunions ──────────────────────────────────────
        # Développeur confirmé (dev >= 3) également très sollicité en réunions
        # (ou >= p75 équipe). Risque : la production souffre de l'overhead réunion.
        if dev >= 3 and ou >= p75 and avg_meet > 80:
            alerts.append({
                "id": f"desequilibre-{u}", "severity": "medium", "type": "desequilibre",
                "icon": "desequilibre", "title": f"Déséquilibre réunions/dev — {name}",
                "description": f"**{dev} contributions dev** mais aussi **{ou} réunions** ({round(avg_meet)} min/jour). La charge meeting empiète sur la production.",
                "employee": name, "team": team, "username": u, "score": score,
                "metric": ou,
                "action": "Déléguer certaines réunions à un représentant. Protéger au moins 3h de focus time par jour.",
            })

    return alerts


# Endpoint GET /hr-analytics/alerts - retourne les alertes RH triées par sévérité, soit sur un mois
# (comparé au mois précédent), soit agrégées sur toute la période disponible (period="all").
# Fait appel à _build_alerts() ci-dessus.
@router.get("/alerts")
def get_hr_alerts(month: str = "2025-10", period: str = "month") -> dict:
    employees = _load_employees()
    severity_order = {"critical": 0, "high": 1, "medium": 2, "low": 3}

    if period == "all":
        c_ji, c_gl, c_ou, c_om, c_od, wdays = _all_months_emp_stats()
        alerts = _build_alerts(employees, c_ji, c_gl, c_ou, c_om, c_od, wdays,
                               {}, {}, {})
    else:
        yr, mo = int(month[:4]), int(month[5:7])
        prev_d = _dt.date(yr, mo, 1) - _dt.timedelta(days=1)
        c_ji, c_gl, c_ou, c_om, c_od, wdays = _month_emp_stats(yr, mo)
        p_ji, p_gl, p_ou, _, _, _ = _month_emp_stats(prev_d.year, prev_d.month)
        alerts = _build_alerts(employees, c_ji, c_gl, c_ou, c_om, c_od, wdays,
                               p_ji, p_gl, p_ou)

    alerts.sort(key=lambda a: (severity_order.get(a["severity"], 9), -a.get("metric", 0)))
    counts = {
        "critical": sum(1 for a in alerts if a["severity"] == "critical"),
        "high":     sum(1 for a in alerts if a["severity"] == "high"),
        "medium":   sum(1 for a in alerts if a["severity"] == "medium"),
        "total":    len(alerts),
    }
    return {"month": month, "period": period, "alerts": alerts, "counts": counts}
