import os
import csv
import json
import requests
from datetime import datetime
from urllib.parse import quote, unquote, urlparse

try:
    from dotenv import load_dotenv

    load_dotenv()
except Exception:
    pass

# -----------------------------
# Configuration POC
# -----------------------------
GITLAB_URL = os.getenv("GITLAB_URL", "https://gitlab.com")  # ex: "https://gitlab.com"
GITLAB_TOKEN = os.getenv("GITLAB_TOKEN", "<TON_TOKEN_ICI>")  # à remplacer ou mettre en env
PROJECT_REF = os.getenv("GITLAB_PROJECT_ID", "<GROUPE/PROJET>")

# Optionnel: limiter la période
SINCE = os.getenv("GITLAB_SINCE", None)  # ex: "2025-01-01T00:00:00Z"
UNTIL = os.getenv("GITLAB_UNTIL", None)  # ex: "2025-01-31T23:59:59Z"

OUTPUT_JSON = "gitlab_commits.json"
OUTPUT_CSV = "gitlab_commits.csv"


# Normalise la référence de projet GitLab (ID, "namespace/projet" ou URL complète)
# en une valeur utilisable directement dans l'URL de l'API GitLab (slash encodé).
def encode_gitlab_project_ref(project_ref: str) -> str:
    """
    GitLab API accepte soit un ID numérique, soit un chemin 'namespace/project'.
    Pour le chemin, il faut URL-encoder le '/' en '%2F'.
    """
    raw = (project_ref or "").strip()

    # Accepte aussi une URL de projet et en extrait le path "namespace/project"
    if raw.startswith("http://") or raw.startswith("https://"):
        parsed = urlparse(raw)
        raw = (parsed.path or "").strip("/")
        # Si l'URL contient des segments GitLab type "/-/" (commits, tree, etc.), on garde la partie projet
        if "/-/" in raw:
            raw = raw.split("/-/", 1)[0]
        # Retire éventuellement le suffixe ".git"
        if raw.endswith(".git"):
            raw = raw[:-4]

    # Évite le double-encodage si l'utilisateur a déjà mis %2F
    return quote(unquote(raw), safe="")


# Récupère tous les commits du projet GitLab configuré via l'API REST v4
# (pagination automatique), utilisé comme script d'ingestion autonome pour le POC.
def fetch_commits():
    if not GITLAB_TOKEN or "<TON_TOKEN_ICI>" in GITLAB_TOKEN:
        raise ValueError("GITLAB_TOKEN n'est pas configuré. Mets ton token dans la variable ou dans l'environnement.")

    if not PROJECT_REF or "<GROUPE/PROJET>" in PROJECT_REF:
        raise ValueError("GITLAB_PROJECT_ID n'est pas configuré. Mets le chemin 'groupe/projet' (ou l'ID numérique) du projet GitLab.")

    headers = {
        "PRIVATE-TOKEN": GITLAB_TOKEN
    }

    # API GitLab: GET /projects/:id/repository/commits
    # doc: https://docs.gitlab.com/ee/api/commits.html#list-repository-commits
    project_ref_encoded = encode_gitlab_project_ref(PROJECT_REF)
    url = f"{GITLAB_URL}/api/v4/projects/{project_ref_encoded}/repository/commits"

    params = {
        "per_page": 100,
    }
    if SINCE:
        params["since"] = SINCE
    if UNTIL:
        params["until"] = UNTIL

    all_commits = []
    page = 1

    while True:
        params["page"] = page
        resp = requests.get(url, headers=headers, params=params)
        resp.raise_for_status()

        commits = resp.json()
        if not commits:
            break

        for c in commits:
            # On extrait les champs utiles et on ajoute project_id pour ton modèle unifié
            simplified = {
                "commit_id": c.get("id"),
                "author_name": c.get("author_name"),
                "author_email": c.get("author_email"),
                "created_at": c.get("created_at"),  # ISO 8601
                "title": c.get("title"),
                "project_ref": PROJECT_REF,
                "web_url": c.get("web_url"),
            }
            all_commits.append(simplified)

        page += 1

    return all_commits


# Sauvegarde la liste de commits au format JSON (export brut, indenté).
def save_json(data, path):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print(f"JSON sauvegardé dans {path}")


# Sauvegarde la liste de commits au format CSV (colonnes = clés du premier commit).
def save_csv(data, path):
    if not data:
        print("Aucune donnée à écrire en CSV.")
        return

    fieldnames = list(data[0].keys())
    with open(path, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(data)
    print(f"CSV sauvegardé dans {path}")


# Point d'entrée du script : orchestre la récupération des commits GitLab
# et leur export en JSON + CSV (fichiers OUTPUT_JSON / OUTPUT_CSV).
def main():
    print("Récupération des commits GitLab...")
    commits = fetch_commits()
    print(f"{len(commits)} commits récupérés.")

    save_json(commits, OUTPUT_JSON)
    save_csv(commits, OUTPUT_CSV)


if __name__ == "__main__":
    main()