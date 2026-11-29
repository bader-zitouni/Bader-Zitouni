from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any, Dict, List, Optional
from urllib.parse import quote

import httpx


# Configuration de connexion a l'API GitLab (URL, token, projet par defaut).
@dataclass(frozen=True)
class GitLabConfig:
    base_url: str
    token: str
    default_project: str


# Construit la configuration GitLab depuis les variables d'environnement (.env).
def load_gitlab_config() -> GitLabConfig:
    return GitLabConfig(
        base_url=os.getenv("GITLAB_URL", "https://gitlab.com").rstrip("/"),
        token=os.getenv("GITLAB_TOKEN", ""),
        default_project=os.getenv("GITLAB_PROJECT_ID", ""),
    )


# Encode l'identifiant de projet pour l'URL de l'API (id numerique inchange,
# chemin "group/project" ou URL complete encode en pourcentage).
def encode_project_ref(project_ref: str) -> str:
    """URL-encode a project path like 'group/project' → 'group%2Fproject'."""
    try:
        int(project_ref)
        return project_ref  # numeric id — no encoding needed
    except ValueError:
        pass
    if project_ref.startswith("http"):
        # Extract path from URL
        from urllib.parse import urlparse
        path = urlparse(project_ref).path.strip("/")
        return quote(path, safe="")
    return quote(project_ref, safe="")


# Client HTTP pour l'API REST GitLab (v4). Utilise par csv_sync.sync_gitlab_to_csv()
# pour alimenter gitlab_enterprise.csv.
class GitLabClient:
    # Initialise le client avec une config explicite ou celle de l'environnement.
    def __init__(self, config: Optional[GitLabConfig] = None):
        self.config = config or load_gitlab_config()
        self._headers = {"PRIVATE-TOKEN": self.config.token}

    # Construit l'URL complete d'un endpoint de l'API v4.
    def _api(self, path: str) -> str:
        return f"{self.config.base_url}/api/v4{path}"

    # Effectue une requete GET authentifiee et retourne le JSON de la reponse.
    def _get(self, url: str, params: dict | None = None) -> Any:
        with httpx.Client(headers=self._headers, timeout=30.0, follow_redirects=True) as client:
            resp = client.get(url, params=params or {})
            resp.raise_for_status()
            return resp.json()

    # Comme _get mais renvoie aussi les en-tetes de reponse (necessaire pour
    # lire x-next-page et paginer dans list_all_commits).
    def _get_with_headers(self, url: str, params: dict | None = None) -> tuple[Any, dict]:
        with httpx.Client(headers=self._headers, timeout=30.0, follow_redirects=True) as client:
            resp = client.get(url, params=params or {})
            resp.raise_for_status()
            return resp.json(), dict(resp.headers)

    # Recupere les metadonnees d'un projet GitLab (nom, id, visibilite...).
    def get_project(self, project_ref: str) -> Dict[str, Any]:
        encoded = encode_project_ref(project_ref)
        return self._get(self._api(f"/projects/{encoded}"))

    # Recupere une seule page de commits (max per_page). Pour tout l'historique,
    # preferer list_all_commits qui gere la pagination.
    def list_commits(
        self,
        project_ref: str,
        since: Optional[str] = None,
        until: Optional[str] = None,
        ref_name: Optional[str] = None,
        per_page: int = 100,
    ) -> List[Dict[str, Any]]:
        encoded = encode_project_ref(project_ref)
        params: Dict[str, Any] = {"per_page": per_page}
        if since:
            params["since"] = since
        if until:
            params["until"] = until
        if ref_name:
            params["ref_name"] = ref_name
        return self._get(self._api(f"/projects/{encoded}/repository/commits"), params)

    # Utilise par csv_sync.sync_gitlab_to_csv() pour recuperer l'historique complet.
    def list_all_commits(
        self,
        project_ref: str,
        since: Optional[str] = None,
        until: Optional[str] = None,
        ref_name: Optional[str] = None,
        max_pages: int = 100,
    ) -> List[Dict[str, Any]]:
        """Recupere TOUS les commits en suivant la pagination GitLab.

        list_commits() ne renvoie qu'une seule page (100 elements max) : sur un
        depot avec plusieurs centaines de commits, la synchronisation CSV en
        perdait silencieusement la majorite.
        """
        encoded = encode_project_ref(project_ref)
        url = self._api(f"/projects/{encoded}/repository/commits")
        out: List[Dict[str, Any]] = []
        page = 1
        while page <= max_pages:
            params: Dict[str, Any] = {"per_page": 100, "page": page}
            if since:
                params["since"] = since
            if until:
                params["until"] = until
            if ref_name:
                params["ref_name"] = ref_name
            batch, headers = self._get_with_headers(url, params)
            if not batch:
                break
            out.extend(batch)
            next_page = headers.get("x-next-page") or headers.get("X-Next-Page") or ""
            if not str(next_page).strip():
                break
            page += 1
        return out

    # Recupere les issues GitLab d'un projet (non utilise par le pipeline CSV actuel,
    # les tickets provenant de Jira).
    def list_issues(
        self,
        project_ref: str,
        state: str = "all",
        updated_after: Optional[str] = None,
        updated_before: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        encoded = encode_project_ref(project_ref)
        params: Dict[str, Any] = {"state": state, "per_page": 100}
        if updated_after:
            params["updated_after"] = updated_after
        if updated_before:
            params["updated_before"] = updated_before
        return self._get(self._api(f"/projects/{encoded}/issues"), params)

    # Recupere les merge requests d'un projet GitLab.
    def list_merge_requests(
        self,
        project_ref: str,
        state: str = "all",
        updated_after: Optional[str] = None,
        updated_before: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        encoded = encode_project_ref(project_ref)
        params: Dict[str, Any] = {"state": state, "per_page": 100}
        if updated_after:
            params["updated_after"] = updated_after
        if updated_before:
            params["updated_before"] = updated_before
        return self._get(self._api(f"/projects/{encoded}/merge_requests"), params)


# Backward-compat aliases (old code used GitlabClient / GitlabConfig)
GitlabConfig = GitLabConfig
GitlabClient = GitLabClient
