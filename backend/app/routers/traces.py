import json
import os
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, HTTPException, Query
from httpx import HTTPStatusError

from ..services.gitlab_client import GitLabClient, load_gitlab_config
from ..services.jira_client import JiraClient, load_jira_config
from ..services.outlook_client import OutlookClient, load_outlook_config
from ..services.ingest_runner import run_full_ingest, get_sync_statuses
router = APIRouter()


# Normalise une date/heure brute (Jira, GitLab ou Outlook) en ISO 8601 UTC (suffixe "Z")
def _to_utc_iso(dt_raw: str | None) -> str | None:
    if not dt_raw:
        return None
    normalized = dt_raw.strip()
    if not normalized:
        return None

    normalized = normalized.replace("Z", "+00:00")
    try:
        dt = datetime.fromisoformat(normalized)
    except ValueError:
        # Jira format example: 2026-04-07T11:28:00.000+0000
        try:
            dt = datetime.strptime(dt_raw, "%Y-%m-%dT%H:%M:%S.%f%z")
        except ValueError:
            return dt_raw

    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


# Calcule la durée en minutes entre deux timestamps ISO (ex: réunion Outlook)
def _duration_minutes(start_iso: str | None, end_iso: str | None) -> int:
    if not start_iso or not end_iso:
        return 0
    try:
        start_dt = datetime.fromisoformat(start_iso.replace("Z", "+00:00"))
        end_dt = datetime.fromisoformat(end_iso.replace("Z", "+00:00"))
    except ValueError:
        return 0
    seconds = max(0, int((end_dt - start_dt).total_seconds()))
    return seconds // 60


# Vérifie si un identifiant personne (email/nom/username) correspond à une ou plusieurs valeurs
# candidates (nom affiché, email...), avec correspondance approximative et par tokens de nom.
# Utilisé pour retrouver les traces Jira/Outlook appartenant à une personne dans person_history().
def _matches_person(person_id: str, *candidate_values: str | None) -> bool:
    needle = (person_id or "").strip().lower()
    if not needle:
        return False

    normalized_needle = "".join(ch for ch in needle if ch.isalnum())
    for value in candidate_values:
        if not value:
            continue
        hay = value.strip().lower()
        if needle in hay:
            return True
        normalized_hay = "".join(ch for ch in hay if ch.isalnum())
        if normalized_needle and normalized_needle in normalized_hay:
            return True
    # Fallback: token-based match ("badr zitouni" in "Badr E. Zitouni")
    tokens = [tok for tok in needle.replace(".", " ").replace("_", " ").split() if tok]
    if not tokens:
        return False
    for value in candidate_values:
        if not value:
            continue
        hay = value.strip().lower()
        if all(tok in hay for tok in tokens):
            return True
    return False


# Scinde un timestamp ISO en (date, heure 24h) séparées, pour l'affichage des traces
def _split_iso_parts(timestamp: str | None) -> tuple[str | None, str | None]:
    if not timestamp:
        return None, None
    try:
        dt = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
    except ValueError:
        return None, None
    dt = dt.astimezone(timezone.utc)
    return dt.date().isoformat(), dt.strftime("%H:%M:%S")


# Construit une phrase descriptive lisible pour une action Jira (création, commentaire, changement de statut...)
def _jira_activity_description(action_type: str, issue_id: str | None, issue_summary: str | None, details: str | None) -> str:
    summary = issue_summary or "Untitled issue"
    key = issue_id or "unknown issue"
    if action_type == "Issue Created":
        return f"Created Jira issue {key} ({summary})."
    if action_type == "Issue Commented":
        return f"Commented on Jira issue {key} ({summary}). {details or ''}".strip()
    if action_type == "Status Changed":
        return f"Changed status of Jira issue {key} ({summary}). {details or ''}".strip()
    if action_type == "Issue Assigned":
        return f"Changed assignee of Jira issue {key} ({summary}). {details or ''}".strip()
    if action_type == "Issue Updated":
        return f"Updated Jira issue {key} ({summary}). {details or ''}".strip()
    return f"Performed '{action_type}' on Jira issue {key} ({summary}). {details or ''}".strip()


# Convertit un identifiant personne en slug sûr pour un nom de fichier (utilisé pour les exports JSON)
def _safe_person_slug(person_id: str) -> str:
    cleaned = "".join(ch if ch.isalnum() or ch in ("-", "_", ".") else "_" for ch in person_id.strip().lower())
    return cleaned or "unknown_person"


# Génère 2 fichiers JSON (traces Jira + commits GitLab) pour une personne, en réutilisant person_history()
# ci-dessous. Écrit dans backend/exports/ par défaut. Utilisé par l'endpoint POST /person-history/export-files.
def export_person_history_files(
    *,
    person_id: str,
    project: str | None = None,
    project_key: str | None = None,
    since: str | None = None,
    until: str | None = None,
    ref_name: str | None = None,
    max_results: int = 50,
    output_dir: str = "exports",
) -> dict:
    payload = person_history(
        person_id=person_id,
        project=project,
        project_key=project_key,
        since=since,
        until=until,
        ref_name=ref_name,
        outlook_user=None,
        max_results=max_results,
    )

    base_dir = Path(output_dir)
    if not base_dir.is_absolute():
        # backend/app/routers -> backend
        base_dir = Path(__file__).resolve().parents[2] / base_dir
    base_dir.mkdir(parents=True, exist_ok=True)

    slug = _safe_person_slug(person_id)
    jira_path = base_dir / f"jira_traces_{slug}.json"
    gitlab_path = base_dir / f"gitlab_commits_{slug}.json"

    jira_payload = {
        "person_id": person_id,
        "generated_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "columns": [
            "member_name",
            "member_email",
            "action_type",
            "issue_id",
            "issue_summary",
            "project_name",
            "timestamp",
            "event_date",
            "event_time_24h",
            "details",
            "activity_description",
        ],
        "jira_traces": payload.get("jira_traces", []),
    }
    gitlab_payload = {
        "person_id": person_id,
        "generated_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "columns": [
            "committer_name",
            "commit_id",
            "commit_message",
            "timestamp",
            "repository_name",
            "branch_name",
            "commit_url",
        ],
        "gitlab_commits": payload.get("gitlab_commits", []),
    }

    jira_path.write_text(json.dumps(jira_payload, ensure_ascii=True, indent=2), encoding="utf-8")
    gitlab_path.write_text(json.dumps(gitlab_payload, ensure_ascii=True, indent=2), encoding="utf-8")

    return {
        "person_id": person_id,
        "jira_file": str(jira_path),
        "gitlab_file": str(gitlab_path),
        "jira_count": len(jira_payload["jira_traces"]),
        "gitlab_count": len(gitlab_payload["gitlab_commits"]),
    }


# Endpoint GET /traces/person-history - agrège l'historique d'activité d'une personne sur les 3 sources
# (tickets/commentaires/changements Jira, commits GitLab, réunions Outlook) en appelant directement
# JiraClient, GitLabClient et OutlookClient (services/*.py). Filtre par correspondance de nom via _matches_person().
@router.get("/person-history", summary="Historique unifié Jira/GitLab/Outlook pour une personne")
def person_history(
    person_id: str = Query(description="Identifiant personne (email, username, ou nom)."),
    project: str | None = Query(default=None, description="Projet GitLab (id, namespace/project, ou URL)."),
    project_key: str | None = Query(default=None, description="Projet Jira (clé, ex: PFE)."),
    since: str | None = Query(default=None, description="Borne début ISO 8601."),
    until: str | None = Query(default=None, description="Borne fin ISO 8601."),
    ref_name: str | None = Query(default=None, description="Branche GitLab optionnelle."),
    outlook_user: str | None = Query(default=None, description="UPN Outlook/Graph (sinon /me)."),
    max_results: int = Query(default=50, description="Nombre max d'éléments par source (1..100)."),
) -> dict:
    normalized_person = person_id.strip().lower()
    if not normalized_person:
        raise HTTPException(status_code=400, detail="person_id est obligatoire.")

    jira_traces: list[dict] = []
    gitlab_commits: list[dict] = []
    outlook_meetings: list[dict] = []
    jira_cfg = load_jira_config()
    if jira_cfg.base_url and jira_cfg.email and jira_cfg.api_token:
        jira_client = JiraClient(jira_cfg)
        try:
            jira_payload = jira_client.search_issues_with_activity(
                project_key=project_key or jira_cfg.project_key,
                max_results=max_results,
            )
            for issue in jira_payload.get("issues", []):
                issue_key = issue.get("key")
                fields = issue.get("fields") or {}
                issue_summary = fields.get("summary")
                project_obj = fields.get("project") or {}
                project_name = project_obj.get("name")

                created_ts = _to_utc_iso(fields.get("created"))
                if created_ts:
                    creator_obj = fields.get("creator") or {}
                    creator_name = creator_obj.get("displayName") or ""
                    creator_email = creator_obj.get("emailAddress") or ""
                    if _matches_person(person_id, creator_name, creator_email):
                        details = "Issue created by person."
                        event_date, event_time_24h = _split_iso_parts(created_ts)
                        jira_traces.append(
                            {
                                "member_name": creator_name,
                                "member_email": creator_email,
                                "action_type": "Issue Created",
                                "issue_id": issue_key,
                                "issue_summary": issue_summary,
                                "project_name": project_name,
                                "timestamp": created_ts,
                                "event_date": event_date,
                                "event_time_24h": event_time_24h,
                                "details": details,
                                "activity_description": _jira_activity_description(
                                    "Issue Created", issue_key, issue_summary, details
                                ),
                            }
                        )

                comments = (fields.get("comment") or {}).get("comments") or []
                for comment in comments:
                    author_obj = comment.get("author") or {}
                    author_name = author_obj.get("displayName") or ""
                    author_email = author_obj.get("emailAddress") or ""
                    if not _matches_person(person_id, author_name, author_email):
                        continue
                    comment_ts = _to_utc_iso(comment.get("created"))
                    details = f"Added comment: {(comment.get('body') or '').__str__()[:280]}"
                    event_date, event_time_24h = _split_iso_parts(comment_ts)
                    jira_traces.append(
                        {
                            "member_name": author_name,
                            "member_email": author_email,
                            "action_type": "Issue Commented",
                            "issue_id": issue_key,
                            "issue_summary": issue_summary,
                            "project_name": project_name,
                            "timestamp": comment_ts,
                            "event_date": event_date,
                            "event_time_24h": event_time_24h,
                            "details": details,
                            "activity_description": _jira_activity_description(
                                "Issue Commented", issue_key, issue_summary, details
                            ),
                        }
                    )

                histories = (issue.get("changelog") or {}).get("histories") or []
                for history in histories:
                    history_author = history.get("author") or {}
                    history_author_name = history_author.get("displayName") or ""
                    history_author_email = history_author.get("emailAddress") or ""
                    if not _matches_person(person_id, history_author_name, history_author_email):
                        continue
                    history_ts = _to_utc_iso(history.get("created"))
                    for item in history.get("items") or []:
                        field_name = (item.get("field") or "").lower()
                        if field_name == "status":
                            details = f"Status: {item.get('fromString')} -> {item.get('toString')}"
                            event_date, event_time_24h = _split_iso_parts(history_ts)
                            jira_traces.append(
                                {
                                    "member_name": history_author_name,
                                    "member_email": history_author_email,
                                    "action_type": "Status Changed",
                                    "issue_id": issue_key,
                                    "issue_summary": issue_summary,
                                    "project_name": project_name,
                                    "timestamp": history_ts,
                                    "event_date": event_date,
                                    "event_time_24h": event_time_24h,
                                    "details": details,
                                    "activity_description": _jira_activity_description(
                                        "Status Changed", issue_key, issue_summary, details
                                    ),
                                }
                            )
                        elif field_name == "assignee":
                            details = f"Assignee: {item.get('fromString')} -> {item.get('toString')}"
                            event_date, event_time_24h = _split_iso_parts(history_ts)
                            jira_traces.append(
                                {
                                    "member_name": history_author_name,
                                    "member_email": history_author_email,
                                    "action_type": "Issue Assigned",
                                    "issue_id": issue_key,
                                    "issue_summary": issue_summary,
                                    "project_name": project_name,
                                    "timestamp": history_ts,
                                    "event_date": event_date,
                                    "event_time_24h": event_time_24h,
                                    "details": details,
                                    "activity_description": _jira_activity_description(
                                        "Issue Assigned", issue_key, issue_summary, details
                                    ),
                                }
                            )
                        else:
                            details = f"{item.get('field')}: {item.get('fromString')} -> {item.get('toString')}"
                            event_date, event_time_24h = _split_iso_parts(history_ts)
                            jira_traces.append(
                                {
                                    "member_name": history_author_name,
                                    "member_email": history_author_email,
                                    "action_type": "Issue Updated",
                                    "issue_id": issue_key,
                                    "issue_summary": issue_summary,
                                    "project_name": project_name,
                                    "timestamp": history_ts,
                                    "event_date": event_date,
                                    "event_time_24h": event_time_24h,
                                    "details": details,
                                    "activity_description": _jira_activity_description(
                                        "Issue Updated", issue_key, issue_summary, details
                                    ),
                                }
                            )
        except HTTPStatusError:
            pass

    gitlab_cfg = load_gitlab_config()
    project_ref = project or gitlab_cfg.default_project
    if gitlab_cfg.token and project_ref:
        gitlab_client = GitLabClient(gitlab_cfg)
        try:
            project_payload = gitlab_client.get_project(project_ref)
            repository_name = project_payload.get("path_with_namespace") or project_payload.get("name") or str(project_ref)
            commits = gitlab_client.list_commits(
                project_ref=project_ref,
                since=since,
                until=until,
                ref_name=ref_name,
                per_page=max_results,
            )
            for c in commits:
                author_name = c.get("author_name") or ""
                author_email = c.get("author_email") or ""
                author_identity = f"{author_name} {author_email}".lower()
                if normalized_person not in author_identity:
                    continue
                commit_id = c.get("id") or c.get("short_id")
                commit_ts = _to_utc_iso(c.get("created_at") or c.get("committed_date"))
                gitlab_commits.append(
                    {
                        "committer_name": author_name,
                        "commit_id": commit_id,
                        "commit_message": c.get("message") or c.get("title"),
                        "timestamp": commit_ts,
                        "repository_name": repository_name,
                        "branch_name": ref_name or "unknown",
                        "commit_url": c.get("web_url"),
                    }
                )
        except HTTPStatusError:
            pass

    outlook_cfg = load_outlook_config()
    if outlook_cfg.access_token:
        outlook_client = OutlookClient(outlook_cfg)
        try:
            meetings = outlook_client.list_events(
                user_principal=outlook_user,
                start_iso=since,
                end_iso=until,
                top=max_results,
            )
            for meeting in meetings:
                attendees = meeting.get("attendees") or []
                attendee_names = [
                    ((a.get("emailAddress") or {}).get("name") or (a.get("emailAddress") or {}).get("address") or "")
                    for a in attendees
                ]
                attendee_lookup = " ".join(attendee_names).lower()
                if normalized_person not in attendee_lookup and normalized_person not in person_id.lower():
                    continue

                start_raw = (meeting.get("start") or {}).get("dateTime")
                end_raw = (meeting.get("end") or {}).get("dateTime")
                start_iso = _to_utc_iso(start_raw)
                end_iso = _to_utc_iso(end_raw)
                organizer_obj = (meeting.get("organizer") or {}).get("emailAddress") or {}
                organizer_name = organizer_obj.get("name") or organizer_obj.get("address")
                location_obj = meeting.get("location") or {}

                outlook_meetings.append(
                    {
                        "attendee_name": person_id,
                        "meeting_subject": meeting.get("subject"),
                        "start_time": start_iso,
                        "end_time": end_iso,
                        "duration_minutes": _duration_minutes(start_iso, end_iso),
                        "location": location_obj.get("displayName"),
                        "organizer_name": organizer_name,
                        "attendees": attendee_names,
                    }
                )
        except HTTPStatusError:
            pass

    jira_traces.sort(key=lambda x: x.get("timestamp") or "", reverse=True)
    gitlab_commits.sort(key=lambda x: x.get("timestamp") or "", reverse=True)
    outlook_meetings.sort(key=lambda x: x.get("start_time") or "", reverse=True)

    return {
        "person_id": person_id,
        "jira_traces": jira_traces[:max_results],
        "gitlab_commits": gitlab_commits[:max_results],
        "outlook_meetings": outlook_meetings[:max_results],
    }


# Endpoint POST /traces/person-history/export-files - déclenche export_person_history_files() ci-dessus
# pour écrire les traces Jira/GitLab d'une personne sur disque au format JSON.
@router.post("/person-history/export-files", summary="Génère 2 fichiers JSON (Jira + GitLab) pour une personne")
def person_history_export_files(
    person_id: str = Query(description="Identifiant personne (email, username, ou nom)."),
    project: str | None = Query(default=None, description="Projet GitLab (id, namespace/project, ou URL)."),
    project_key: str | None = Query(default=None, description="Projet Jira (clé, ex: PFE)."),
    since: str | None = Query(default=None, description="Borne début ISO 8601."),
    until: str | None = Query(default=None, description="Borne fin ISO 8601."),
    ref_name: str | None = Query(default=None, description="Branche GitLab optionnelle."),
    max_results: int = Query(default=100, description="Nombre max d'éléments par source (1..100)."),
    output_dir: str = Query(default="exports", description="Répertoire cible des fichiers JSON."),
) -> dict:
    return export_person_history_files(
        person_id=person_id,
        project=project,
        project_key=project_key,
        since=since,
        until=until,
        ref_name=ref_name,
        max_results=max_results,
        output_dir=output_dir,
    )


# Endpoint GET /traces/config - expose la configuration active (URLs, présence de credentials) des 3
# connecteurs Jira/GitLab/Outlook, sans jamais renvoyer les secrets eux-mêmes. Utile pour diagnostiquer l'intégration.
@router.get("/config", summary="Configuration active des sources (sans secrets)")
def traces_config() -> dict:
    gl = load_gitlab_config()
    ji = load_jira_config()
    ou = load_outlook_config()
    return {
        "gitlab": {
            "base_url": gl.base_url,
            "default_project": gl.default_project,
            "has_token": bool(gl.token),
        },
        "jira": {
            "base_url": ji.base_url,
            "default_project_key": ji.project_key,
            "has_credentials": bool(ji.email and ji.api_token),
        },
        "outlook": {
            "graph_base_url": ou.graph_base_url,
            "has_token": bool(ou.access_token),
        },
    }


# Endpoint GET /traces/outlook - stub MVP retournant une liste vide (placeholder avant intégration Graph)
@router.get("/outlook", summary="Liste des traces Outlook (mock pour le MVP)")
def list_outlook_traces() -> dict:
    # TODO: à remplacer par un appel réel à Microsoft Graph
    return {"items": []}


# Endpoint GET /traces/teams - stub MVP retournant une liste vide (placeholder avant intégration Graph/Teams)
@router.get("/teams", summary="Liste des traces Teams (mock pour le MVP)")
def list_teams_traces() -> dict:
    # TODO: à remplacer par un appel réel à Microsoft Graph
    return {"items": []}


# Endpoint GET /traces/git - stub MVP retournant une liste vide (non utilisé, remplacé par /gitlab/*)
@router.get("/git", summary="Liste des traces Git/GitLab (mock pour le MVP)")
def list_git_traces() -> dict:
    return {"items": []}


# Endpoint GET /traces/jira/issues - liste les tickets Jira d'un projet (JQL personnalisé possible).
# Fait appel à JiraClient.search_issues() dans services/jira_client.py.
@router.get("/jira/issues", summary="Traces Jira - tickets (POC)")
def jira_issues(
    project_key: str | None = Query(default=None, description="Clé projet Jira, ex: PFE"),
    jql: str | None = Query(default=None, description="JQL personnalisé, ex: project = PFE ORDER BY updated DESC"),
    max_results: int = Query(default=20, description="Nombre max de tickets (1..100)"),
) -> dict:
    cfg = load_jira_config()
    if not cfg.base_url or not cfg.email or not cfg.api_token:
        raise HTTPException(
            status_code=400,
            detail="Configuration Jira incomplète. Renseigne JIRA_BASE_URL, JIRA_EMAIL, JIRA_API_TOKEN.",
        )

    effective_project_key = project_key or cfg.project_key
    client = JiraClient(cfg)

    try:
        payload = client.search_issues(
            project_key=effective_project_key,
            jql=jql,
            max_results=max_results,
        )
    except HTTPStatusError as exc:
        status = exc.response.status_code
        if status in (401, 403):
            raise HTTPException(
                status_code=401,
                detail="Accès Jira refusé. Vérifie JIRA_EMAIL/JIRA_API_TOKEN et les permissions.",
            ) from exc
        raise HTTPException(status_code=502, detail=f"Erreur Jira API ({status}).") from exc

    items = []
    for issue in payload.get("issues", []):
        fields = issue.get("fields") or {}
        project_obj = fields.get("project") or {}
        assignee_obj = fields.get("assignee") or {}
        status_obj = fields.get("status") or {}
        priority_obj = fields.get("priority") or {}
        issuetype_obj = fields.get("issuetype") or {}
        items.append(
            {
                "id": issue.get("id"),
                "key": issue.get("key"),
                "summary": fields.get("summary"),
                "project_key": project_obj.get("key"),
                "project_name": project_obj.get("name"),
                "status": status_obj.get("name"),
                "priority": priority_obj.get("name"),
                "issue_type": issuetype_obj.get("name"),
                "assignee": assignee_obj.get("displayName"),
                "created": fields.get("created"),
                "updated": fields.get("updated"),
                "web_url": f"{cfg.base_url}/browse/{issue.get('key')}" if issue.get("key") else None,
            }
        )

    return {
        "project_key": effective_project_key,
        "total": payload.get("total", len(items)),
        "count": len(items),
        "items": items,
    }


# Endpoint GET /traces/gitlab/commits - liste les commits d'un projet GitLab sur une période.
# Fait appel à GitLabClient.list_commits() dans services/gitlab_client.py.
@router.get("/gitlab/commits", summary="Traces GitLab - commits (POC)")
def gitlab_commits(
    project: str | None = Query(default=None, description="Project ID numérique, 'groupe/projet', ou URL du projet"),
    since: str | None = Query(default=None, description="ISO 8601, ex: 2026-02-01T00:00:00Z"),
    until: str | None = Query(default=None, description="ISO 8601, ex: 2026-02-28T23:59:59Z"),
    ref_name: str | None = Query(default=None, description="Branche/tag, ex: main"),
) -> dict:
    cfg = load_gitlab_config()
    if not cfg.token:
        raise HTTPException(status_code=400, detail="GITLAB_TOKEN manquant (variable d'environnement).")
    project_ref = project or cfg.default_project
    if not project_ref:
        raise HTTPException(status_code=400, detail="Projet manquant: passe ?project=... ou définis GITLAB_PROJECT_ID.")

    client = GitLabClient(cfg)
    try:
        commits = client.list_commits(project_ref=project_ref, since=since, until=until, ref_name=ref_name)
    except HTTPStatusError as exc:
        status = exc.response.status_code
        if status in (401, 403):
            raise HTTPException(
                status_code=401,
                detail=(
                    "Token GitLab invalide ou sans permission read_api. "
                    "Vérifie GITLAB_TOKEN."
                ),
            ) from exc
        if status == 404:
            raise HTTPException(
                status_code=404,
                detail=(
                    "Projet GitLab introuvable pour ce token. "
                    "Vérifie le paramètre project et les droits du token."
                ),
            ) from exc
        raise HTTPException(
            status_code=502,
            detail=f"Erreur GitLab API pendant la récupération des commits ({status}).",
        ) from exc

    items = [
        {
            "commit_id": c.get("id"),
            "author_name": c.get("author_name"),
            "author_email": c.get("author_email"),
            "created_at": c.get("created_at"),
            "title": c.get("title"),
            "web_url": c.get("web_url"),
            "project_ref": project_ref,
        }
        for c in commits
    ]
    return {"items": items}


# Endpoint GET /traces/gitlab/issues - liste les issues GitLab d'un projet, filtrables par état/date.
# Fait appel à GitLabClient.list_issues() dans services/gitlab_client.py.
@router.get("/gitlab/issues", summary="Traces GitLab - issues (POC)")
def gitlab_issues(
    project: str | None = Query(default=None, description="Project ID numérique, 'groupe/projet', ou URL du projet"),
    state: str = Query(default="all", description="all|opened|closed"),
    updated_after: str | None = Query(default=None, description="ISO 8601"),
    updated_before: str | None = Query(default=None, description="ISO 8601"),
) -> dict:
    cfg = load_gitlab_config()
    if not cfg.token:
        raise HTTPException(status_code=400, detail="GITLAB_TOKEN manquant (variable d'environnement).")
    project_ref = project or cfg.default_project
    if not project_ref:
        raise HTTPException(status_code=400, detail="Projet manquant: passe ?project=... ou définis GITLAB_PROJECT_ID.")

    client = GitLabClient(cfg)
    issues = client.list_issues(
        project_ref=project_ref,
        state=state,
        updated_after=updated_after,
        updated_before=updated_before,
    )
    items = [
        {
            "issue_iid": i.get("iid"),
            "title": i.get("title"),
            "state": i.get("state"),
            "created_at": i.get("created_at"),
            "updated_at": i.get("updated_at"),
            "closed_at": i.get("closed_at"),
            "web_url": i.get("web_url"),
            "labels": i.get("labels") or [],
            "assignees": [a.get("username") for a in (i.get("assignees") or [])],
            "project_ref": project_ref,
        }
        for i in issues
    ]
    return {"items": items}


# Endpoint GET /traces/gitlab/merge-requests - liste les merge requests GitLab d'un projet, filtrables par état/date.
# Fait appel à GitLabClient.list_merge_requests() dans services/gitlab_client.py.
@router.get("/gitlab/merge-requests", summary="Traces GitLab - merge requests (POC)")
def gitlab_merge_requests(
    project: str | None = Query(default=None, description="Project ID numérique, 'groupe/projet', ou URL du projet"),
    state: str = Query(default="all", description="all|opened|closed|merged"),
    updated_after: str | None = Query(default=None, description="ISO 8601"),
    updated_before: str | None = Query(default=None, description="ISO 8601"),
) -> dict:
    cfg = load_gitlab_config()
    if not cfg.token:
        raise HTTPException(status_code=400, detail="GITLAB_TOKEN manquant (variable d'environnement).")
    project_ref = project or cfg.default_project
    if not project_ref:
        raise HTTPException(status_code=400, detail="Projet manquant: passe ?project=... ou définis GITLAB_PROJECT_ID.")

    client = GitLabClient(cfg)
    mrs = client.list_merge_requests(
        project_ref=project_ref,
        state=state,
        updated_after=updated_after,
        updated_before=updated_before,
    )
    items = [
        {
            "mr_iid": m.get("iid"),
            "title": m.get("title"),
            "state": m.get("state"),
            "created_at": m.get("created_at"),
            "updated_at": m.get("updated_at"),
            "merged_at": m.get("merged_at"),
            "web_url": m.get("web_url"),
            "source_branch": m.get("source_branch"),
            "target_branch": m.get("target_branch"),
            "author": (m.get("author") or {}).get("username"),
            "project_ref": project_ref,
        }
        for m in mrs
    ]
    return {"items": items}


@router.post("/ingest", summary="Ingest Jira + Outlook + GitLab traces into the database")
def ingest_all(
    project: str | None = Query(default=None, description="GitLab project ref"),
    since: str | None = Query(default=None, description="ISO 8601 start date"),
    until: str | None = Query(default=None, description="ISO 8601 end date"),
) -> dict:
    """Manual/on-demand trigger. The same logic also runs automatically on a timer —
    see services/scheduler.py — so this is only needed to force an immediate refresh."""
    return run_full_ingest(project=project, since=since, until=until)


# Endpoint GET /traces/sync-status - indique la date de dernière synchronisation réussie pour chaque
# source (Jira/GitLab/Outlook). Fait appel à get_sync_statuses() dans services/ingest_runner.py.
@router.get("/sync-status", summary="Fraîcheur des sources (dernière synchro par source)")
def sync_status() -> dict:
    return {"sources": get_sync_statuses()}
