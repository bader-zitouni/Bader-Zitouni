"""Genere des tickets Jira antidates (janvier -> septembre 2026) dans
datasets/jira_enterprise.csv.

Pourquoi ce script existe : l'API Jira Cloud impose created = maintenant, il est
donc impossible de creer par API un ticket date de mars. Pour que le modele ML
dispose d'un historique exploitable sur toute la periode, les tickets antidates
sont ecrits directement dans le CSV que lit le modele.

Les cles generees commencent a VER-101 pour ne jamais entrer en collision avec
les vrais tickets VER-1..VER-15 synchronises depuis l'API (sync_jira_to_csv
deduplique par 'key' et conserve les lignes absentes de l'API).
"""
from __future__ import annotations

import csv
import random
from datetime import date, timedelta
from pathlib import Path

SEED = 20260905
random.seed(SEED)

CSV = Path(__file__).resolve().parents[1] / "datasets" / "jira_enterprise.csv"
COLUMNS = ["key", "title", "type", "status", "priority", "labels", "assignee",
           "created_date", "started_date", "completed_date",
           "total_duration", "active_duration", "source", "project"]

START = date(2026, 1, 5)     # premier lundi de 2026
END   = date(2026, 9, 5)     # aujourd'hui
KEY_OFFSET = 101

MAIN = "badreddine.zitouni"
COLLAB = "ouerfelimohamedaziz"

# Conges : 2 semaines en aout (periode de conges classique)
VACATION = (date(2026, 8, 3), date(2026, 8, 14))

TITLES = [
    ("Concevoir le modele de donnees pseudonymise (RGPD)", "Tâche", "High"),
    ("Mettre en place le squelette FastAPI + SQLAlchemy", "Tâche", "Medium"),
    ("Initialiser le frontend React + Vite + TypeScript", "Tâche", "Medium"),
    ("Integrer l'ingestion des commits GitLab", "Tâche", "High"),
    ("Corriger l'encodage URL des refs projet GitLab", "Bug", "High"),
    ("Integrer le changelog Jira dans la table Activity", "Tâche", "Medium"),
    ("Integrer le calendrier Outlook via Microsoft Graph", "Tâche", "High"),
    ("Rapport de charge IA quotidien via Ollama", "Story", "Medium"),
    ("Entrainer le classifieur de charge scikit-learn", "Story", "High"),
    ("Construire le dashboard manager (calendrier, KPI)", "Story", "Medium"),
    ("Authentification JWT et controle d'acces", "Tâche", "High"),
    ("Chatbot RH ARIA (RAG sur les donnees de charge)", "Story", "Medium"),
    ("Panneau d'alertes RH (detection de surcharge)", "Tâche", "Medium"),
    ("Job de synchronisation periodique APScheduler", "Tâche", "Low"),
    ("Corriger la deduplication des dates timezone-aware", "Bug", "Medium"),
    ("Heatmap de presence par equipe", "Story", "Medium"),
    ("Comparaison de charge entre deux mois", "Story", "Low"),
    ("Export des indicateurs en CSV", "Tâche", "Low"),
    ("Optimiser le chargement des datasets pandas", "Tâche", "Medium"),
    ("Gerer l'expiration du token Microsoft Graph", "Bug", "High"),
    ("Recherche d'employe avec filtres par equipe", "Story", "Medium"),
    ("Tests unitaires du calcul d'indicateurs", "Tâche", "Medium"),
    ("Documentation de l'architecture d'ingestion", "Tâche", "Low"),
    ("Unifier les identites multi-sources", "Tâche", "High"),
    ("Refactoriser le calcul du taux d'activite", "Tâche", "Medium"),
    ("Ajouter la pagination sur la liste des traces", "Tâche", "Low"),
    ("Corriger le badge de synchronisation en erreur", "Bug", "Medium"),
    ("Ameliorer les prompts du rapport mensuel", "Story", "Low"),
    ("Securiser les endpoints avec verification JWT", "Tâche", "High"),
    ("Mettre en cache les predictions du modele", "Tâche", "Medium"),
]


def workdays(a: date, b: date):
    d = a
    while d <= b:
        if d.weekday() < 5:
            yield d
        d += timedelta(days=1)


def on_vacation(d: date) -> bool:
    return VACATION[0] <= d <= VACATION[1]


def add_workdays(d: date, n: int) -> date:
    cur = d
    left = n
    while left > 0:
        cur += timedelta(days=1)
        if cur.weekday() < 5:
            left -= 1
    return cur


def main() -> None:
    existing = []
    if CSV.exists():
        with CSV.open(newline="", encoding="utf-8") as fh:
            existing = list(csv.DictReader(fh))
    known = {r["key"] for r in existing if r.get("key")}

    days = [d for d in workdays(START, END) if not on_vacation(d)]
    rows = []
    idx = 0

    # Un ticket demarre en moyenne tous les ~2,5 jours ouvres, dure 6 a 18 jours
    # ouvres : les cycles se chevauchent, ce qui donne ~3-5 taches actives/jour.
    cursor = 0
    while cursor < len(days):
        created = days[cursor]
        title, ttype, priority = TITLES[idx % len(TITLES)]
        suffix = f" (phase {idx // len(TITLES) + 1})" if idx >= len(TITLES) else ""
        key = f"VER-{KEY_OFFSET + idx}"
        idx += 1
        if key in known:
            cursor += 1
            continue

        assignee = MAIN if random.random() < 0.68 else COLLAB
        start_delay = random.choice([0, 0, 1, 1, 2, 3])
        started = add_workdays(created, start_delay)
        duration = random.randint(6, 18)
        completed = add_workdays(started, duration)

        # Un ticket ne reste ouvert que s'il est recent : sans date de fin,
        # csv_loader lui affecte 2030-12-31 et il resterait "actif" indefiniment,
        # ce qui ferait grimper la charge mois apres mois de facon irrealiste.
        recent = (END - created).days <= 45
        still_open = (recent and random.random() < 0.45) or completed > END
        if still_open:
            status, completed_s = ("En cours" if started <= END else "À faire"), ""
        else:
            status, completed_s = "Terminé", completed.isoformat()

        rows.append({
            "key": key,
            "title": title + suffix,
            "type": ttype,
            "status": status,
            "priority": priority,
            "labels": "",
            "assignee": assignee,
            "created_date": created.isoformat(),
            "started_date": started.isoformat() if started <= END else "",
            "completed_date": completed_s,
            "total_duration": "",
            "active_duration": "",
            "source": "jira",
            "project": "VER",
        })
        cursor += random.choice([2, 2, 3, 3, 4])

    with CSV.open("a", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=COLUMNS)
        for r in rows:
            w.writerow(r)

    done = sum(1 for r in rows if r["completed_date"])
    print(f"{len(rows)} tickets ajoutes ({rows[0]['key']} -> {rows[-1]['key']})")
    print(f"  periode   : {rows[0]['created_date']} -> {rows[-1]['created_date']}")
    print(f"  termines  : {done} | ouverts : {len(rows)-done}")
    for a in (MAIN, COLLAB):
        print(f"  {a:22s}: {sum(1 for r in rows if r['assignee']==a)}")


if __name__ == "__main__":
    main()
