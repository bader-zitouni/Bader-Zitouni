import httpx
import os
import json
from datetime import datetime
from typing import List, Dict, Any, Optional
from dataclasses import dataclass
from pathlib import Path

# Configuration de connexion a l'API Jira Cloud (URL, identifiants, projet).
@dataclass(frozen=True)
class JiraConfig:
    base_url: str
    email: str
    api_token: str
    project_key: str

# Construit la configuration Jira depuis les variables d'environnement (.env).
def load_jira_config() -> JiraConfig:
    return JiraConfig(
        base_url=os.getenv("JIRA_BASE_URL", "").rstrip("/"),
        email=os.getenv("JIRA_EMAIL", ""),
        api_token=os.getenv("JIRA_API_TOKEN", ""),
        project_key=os.getenv("JIRA_PROJECT_KEY", "KAN")
    )

# Client HTTP pour l'API REST Jira Cloud (v3). Utilise par csv_sync.sync_jira_to_csv()
# pour alimenter jira_enterprise.csv.
class JiraClient:
    # Initialise le client avec une config explicite ou celle de l'environnement.
    def __init__(self, config: Optional[JiraConfig] = None):
        self.config = config or load_jira_config()
        self.base_url = self.config.base_url
        self.auth = (self.config.email, self.config.api_token)

    # Recupere l'historique detaille (changelog) des issues modifiees sur les 7
    # derniers jours : une ligne par evenement (creation + chaque changement de champ).
    # Non utilise par le pipeline CSV (voir get_issue_snapshots pour ca) ; sert au
    # script autonome en bas de fichier.
    def get_detailed_traces(self) -> List[Dict[str, Any]]:
        # STEP 1: Get Issue IDs using the NEW replacement endpoint
        id_search_url = f"{self.base_url}/rest/api/3/search/jql"
        id_payload = {
            "jql": f"project = '{self.config.project_key}' AND updated >= '-7d'",
            "maxResults": 50
        }

        try:
            with httpx.Client(auth=self.auth, timeout=30.0) as client:
                id_resp = client.post(id_search_url, json=id_payload)
                if id_resp.status_code != 200:
                    raise ValueError(f"Jira ID search error {id_resp.status_code}: {id_resp.text[:300]}")

                issue_ids = [issue["id"] for issue in id_resp.json().get("issues", [])]
                if not issue_ids:
                    return []

                # STEP 2: Use Bulk Fetch to get details & changelog for those IDs
                bulk_fetch_url = f"{self.base_url}/rest/api/3/issue/bulkfetch"
                bulk_payload = {
                    "issueIdsOrKeys": issue_ids,
                    "fields": ["summary", "status", "updated", "created", "creator"],
                    "expand": ["changelog"]
                }

                bulk_resp = client.post(bulk_fetch_url, json=bulk_payload)
                if bulk_resp.status_code != 200:
                    raise ValueError(f"Jira bulk fetch error {bulk_resp.status_code}: {bulk_resp.text[:300]}")

                issues = bulk_resp.json().get("issues", [])
        except ValueError:
            raise
        except Exception as e:
            raise ValueError(f"Jira request failed: {e}") from e

        detailed_traces = []
        for issue in issues:
            summary = issue["fields"]["summary"]
            issue_key = issue["key"]
            
            # CAPTURE CREATION
            creator = issue["fields"].get("creator", {}).get("displayName", "Unknown")
            detailed_traces.append({
                "member_name": creator,
                "action_type": "Created Task",
                "issue_id": issue_key,
                "issue_summary": summary,
                "timestamp": issue["fields"]["created"],
                "details": f"Created task '{summary}'"
            })

            # CAPTURE HISTORY (Traces)
            histories = issue.get("changelog", {}).get("histories", [])
            for history in histories:
                author = history["author"]["displayName"]
                timestamp = history["created"]
                for item in history["items"]:
                    field = item["field"].capitalize()
                    from_val = item.get("fromString") or "None"
                    to_val = item.get("toString") or "None"
                    
                    detailed_traces.append({
                        "member_name": author,
                        "action_type": f"Modified {field}",
                        "issue_id": issue_key,
                        "issue_summary": summary,
                        "timestamp": timestamp,
                        "details": f"Changed {field} from '{from_val}' to '{to_val}'"
                    })
        
        detailed_traces.sort(key=lambda x: x['timestamp'], reverse=True)
        return detailed_traces

    # Statuses that count as "not started yet" / "finished", used to derive
    # started_date / completed_date from the status-change history below.
    # Includes both the French and English labels Jira templates commonly use.
    _TODO_LIKE = {"à faire", "to do", "backlog", "open", "new"}
    _DONE_LIKE = {"terminé", "done", "closed", "résolu", "resolved"}

    # Appele par csv_sync.sync_jira_to_csv() pour synchroniser jira_enterprise.csv.
    def get_issue_snapshots(self) -> List[Dict[str, Any]]:
        """Fetch every issue in the configured project as one row per issue
        (status, priority, assignee, created/started/completed dates) —
        matching the jira_enterprise.csv schema. Unlike get_detailed_traces()
        (one row per changelog event), this is one row per issue.
        """
        id_search_url = f"{self.base_url}/rest/api/3/search/jql"
        id_payload = {"jql": f"project = '{self.config.project_key}'", "maxResults": 100}

        try:
            with httpx.Client(auth=self.auth, timeout=30.0) as client:
                id_resp = client.post(id_search_url, json=id_payload)
                if id_resp.status_code != 200:
                    raise ValueError(f"Jira ID search error {id_resp.status_code}: {id_resp.text[:300]}")

                issue_ids = [issue["id"] for issue in id_resp.json().get("issues", [])]
                if not issue_ids:
                    return []

                bulk_resp = client.post(
                    f"{self.base_url}/rest/api/3/issue/bulkfetch",
                    json={
                        "issueIdsOrKeys": issue_ids,
                        "fields": ["summary", "status", "priority", "issuetype", "assignee", "created", "labels"],
                        "expand": ["changelog"],
                    },
                )
                if bulk_resp.status_code != 200:
                    raise ValueError(f"Jira bulk fetch error {bulk_resp.status_code}: {bulk_resp.text[:300]}")
                issues = bulk_resp.json().get("issues", [])
        except ValueError:
            raise
        except Exception as e:
            raise ValueError(f"Jira request failed: {e}") from e

        snapshots = []
        for issue in issues:
            fields = issue.get("fields", {})
            assignee = fields.get("assignee") or {}

            started_date = None
            completed_date = None
            histories = sorted(
                issue.get("changelog", {}).get("histories") or [],
                key=lambda h: h.get("created", ""),
            )
            for history in histories:
                ts = history.get("created")
                for item in history.get("items", []):
                    if (item.get("field") or "").lower() != "status":
                        continue
                    to_status = (item.get("toString") or "").strip().lower()
                    if started_date is None and to_status not in self._TODO_LIKE:
                        started_date = ts
                    if to_status in self._DONE_LIKE:
                        completed_date = ts

            snapshots.append({
                "key":            issue.get("key"),
                "title":          fields.get("summary") or "",
                "type":           (fields.get("issuetype") or {}).get("name") or "",
                "status":         (fields.get("status") or {}).get("name") or "",
                "priority":       (fields.get("priority") or {}).get("name") or "",
                "labels":         ";".join(fields.get("labels") or []),
                "assignee_email": assignee.get("emailAddress") or "",
                "assignee_name":  assignee.get("displayName") or "",
                "created_date":   fields.get("created") or "",
                "started_date":   started_date or "",
                "completed_date": completed_date or "",
                "project":        self.config.project_key,
            })

        return snapshots

# Script de test manuel (execution directe du fichier) : verifie la connexion
# Jira et exporte un extrait des traces dans jira_detailed_traces.json.
if __name__ == "__main__":
    from dotenv import load_dotenv
    env_path = Path(__file__).resolve().parents[3] / ".env"
    load_dotenv(dotenv_path=env_path)

    client = JiraClient()
    print(f"Connected to: {client.base_url} (Enhanced JQL Mode)")
    
    traces = client.get_detailed_traces()
    
    output = {
        "person_id": "badr.zitouni",
        "generated_at": datetime.utcnow().isoformat() + "Z",
        "jira_traces": traces
    }
    
    with open("jira_detailed_traces.json", "w", encoding='utf-8') as f:
        json.dump(output, f, indent=2)
    
    print(f"Successfully generated jira_detailed_traces.json with {len(traces)} traces.")