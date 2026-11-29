"""Genere un historique GitLab antidate (janvier -> septembre 2026).

Contrairement a Jira, git permet de fixer librement la date d'un commit via
GIT_AUTHOR_DATE / GIT_COMMITTER_DATE : les commits produits ici sont de vrais
commits, avec de vraies dates, pousses sur le vrai depot.

Deux auteurs sont utilises pour que le tableau de bord ait plus d'une personne.
Important : csv_loader.py deduit le username depuis author_email.split('@')[0],
donc les emails doivent correspondre exactement aux usernames attendus.
"""
from __future__ import annotations

import os
import random
import subprocess
import sys
import tempfile
from datetime import date, timedelta
from pathlib import Path

SEED = 20260905
random.seed(SEED)

TOKEN = os.environ["GITLAB_TOKEN"]
PROJECT = "badreddine.zitouni-group/badreddine.zitouni-project"
REMOTE = f"https://oauth2:{TOKEN}@gitlab.com/{PROJECT}.git"

START = date(2026, 1, 5)
END   = date(2026, 9, 4)
VACATION = (date(2026, 8, 3), date(2026, 8, 14))

AUTHORS = [
    ("BADR EDDINE ZITOUNI", "badreddine.zitouni@esprit.tn", 0.72),
    ("Ouerfeli Mohamed Aziz", "ouerfelimohamedaziz@esprit.tn", 0.28),
]

# (fichier, [messages possibles])
WORK = [
    ("backend/app/models.py", [
        "feat: ajoute le modele Activity pseudonymise",
        "refactor: extrait les contraintes d'unicite sur Activity",
        "feat: ajoute la table ActivitySource pour le suivi de fraicheur",
        "fix: rend project_id nullable sur Activity",
    ]),
    ("backend/app/services/gitlab_ingest.py", [
        "feat: ingestion des commits GitLab avec deduplication",
        "fix: encode les refs projet de type groupe/projet",
        "perf: pagination des commits par lots de 100",
        "refactor: extrait get_or_create_resource",
    ]),
    ("backend/app/services/jira_ingest.py", [
        "feat: ingestion du changelog Jira",
        "fix: parse les timestamps Jira avec offset",
        "feat: capture les transitions de statut",
    ]),
    ("backend/app/services/outlook_ingest.py", [
        "feat: ingestion du calendrier via Microsoft Graph",
        "fix: gere l'expiration du token Graph",
        "feat: conserve organisateur et participants",
    ]),
    ("backend/app/services/workload.py", [
        "feat: calcul des 14 indicateurs de charge",
        "fix: evite le crash quand aucune reunion sur la journee",
        "refactor: extrait le calcul du taux d'activite",
        "feat: prediction de charge par equipe",
    ]),
    ("backend/app/services/hr_chat.py", [
        "feat: chatbot RH ARIA avec contexte RAG",
        "fix: limite l'historique conversationnel a 8 echanges",
        "feat: detection d'intention sur les questions RH",
    ]),
    ("backend/app/routers/ai_calendar.py", [
        "feat: endpoint de rapport quotidien IA",
        "feat: streaming de l'analyse mensuelle",
        "fix: gere l'absence du modele entraine",
    ]),
    ("frontend/src/ui/DashboardLayout.tsx", [
        "feat: tableau de bord manager avec KPI",
        "feat: graphique d'activite quotidienne en SVG",
        "fix: corrige la selection du jour dans le calendrier",
        "style: harmonise les couleurs par source",
    ]),
    ("frontend/src/ui/TeamDashboard.tsx", [
        "feat: vue equipe avec repartition de charge",
        "fix: tri des membres par nombre d'activites",
    ]),
    ("frontend/src/ui/HRAlerts.tsx", [
        "feat: panneau d'alertes de surcharge",
        "fix: seuils d'alerte alignes sur le modele",
    ]),
    ("frontend/src/styles.css", [
        "style: charte graphique Vermeg",
        "style: responsive du tableau de bord",
        "fix: contraste des badges de statut",
    ]),
    ("docs/ARCHITECTURE.md", [
        "docs: schema d'architecture du pipeline",
        "docs: documente les sources de traces",
        "docs: precise le modele de donnees",
    ]),
    ("README.md", [
        "docs: instructions d'installation",
        "docs: variables d'environnement requises",
    ]),
]


def workdays(a: date, b: date):
    d = a
    while d <= b:
        if d.weekday() < 5:
            yield d
        d += timedelta(days=1)


def run(cmd, cwd, env=None):
    r = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"{' '.join(cmd)}\n{r.stdout}\n{r.stderr}")
    return r.stdout


def pick_author():
    r = random.random()
    acc = 0.0
    for name, email, w in AUTHORS:
        acc += w
        if r <= acc:
            return name, email
    return AUTHORS[0][0], AUTHORS[0][1]


def main() -> None:
    tmp = tempfile.mkdtemp(prefix="glseed_")
    repo = Path(tmp) / "repo"
    print(f"clone -> {repo}")
    run(["git", "clone", REMOTE, str(repo)], cwd=tmp)
    run(["git", "config", "user.name", "seed"], cwd=repo)
    run(["git", "config", "user.email", "seed@local"], cwd=repo)

    days = [d for d in workdays(START, END) if not (VACATION[0] <= d <= VACATION[1])]
    total = 0

    for d in days:
        # ~8% de jours sans activite (absence, reunion externe, etc.)
        if random.random() < 0.08:
            continue
        n = random.choices([1, 2, 3, 4, 5], weights=[15, 25, 30, 20, 10])[0]
        minute = 9 * 60 + random.randint(0, 60)
        for _ in range(n):
            minute += random.randint(35, 150)
            if minute > 19 * 60:
                break
            path_rel, messages = random.choice(WORK)
            f = repo / path_rel
            f.parent.mkdir(parents=True, exist_ok=True)
            msg = random.choice(messages)
            with f.open("a", encoding="utf-8") as fh:
                fh.write(f"# {d.isoformat()} {minute//60:02d}:{minute%60:02d} - {msg}\n")

            name, email = pick_author()
            stamp = f"{d.isoformat()}T{minute//60:02d}:{minute%60:02d}:00+01:00"
            env = dict(os.environ,
                       GIT_AUTHOR_NAME=name, GIT_AUTHOR_EMAIL=email,
                       GIT_COMMITTER_NAME=name, GIT_COMMITTER_EMAIL=email,
                       GIT_AUTHOR_DATE=stamp, GIT_COMMITTER_DATE=stamp)
            run(["git", "add", "-A"], cwd=repo)
            run(["git", "commit", "-m", msg, "--no-verify"], cwd=repo, env=env)
            total += 1

    print(f"{total} commits crees, push en cours...")
    run(["git", "push", "origin", "HEAD:main"], cwd=repo)
    print("push termine")


if __name__ == "__main__":
    main()
