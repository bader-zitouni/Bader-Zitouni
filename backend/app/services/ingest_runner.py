from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select

from ..db import SessionLocal
from ..models import ActivitySource
from .csv_sync import sync_employees_to_db, sync_gitlab_to_csv, sync_jira_to_csv, sync_outlook_to_csv


def get_or_create_source(db, name: str) -> ActivitySource:
    """Retourne (ou cree) la ligne de suivi d'une source de synchronisation."""
    obj = db.scalar(select(ActivitySource).where(ActivitySource.name == name))
    if not obj:
        obj = ActivitySource(name=name)
        db.add(obj)
        db.flush()
    return obj


def _stamp_sync_result(source_name: str, result: dict[str, Any]) -> None:
    """Enregistre la fraicheur/l'issue d'une synchro pour le badge 'Live'.

    C'est la seule donnee du pipeline qui reste en base : elle est produite par
    l'application elle-meme et n'est recuperable depuis aucune API externe.
    """
    is_error = bool(result.get("error"))
    with SessionLocal() as db:
        source = get_or_create_source(db, source_name)
        source.last_synced_at = datetime.now(timezone.utc)
        source.last_sync_status = "error" if is_error else "ok"
        source.last_sync_message = json.dumps(result)[:2000]
        db.commit()


# Utilise par le routeur routers/traces.py (POST /traces/ingest) et par
# scheduler.py (job periodique automatique).
def run_full_ingest(
    *,
    project: str | None = None,
    since: str | None = None,
    until: str | None = None,
) -> dict[str, Any]:
    """Recupere les donnees fraiches de Jira, Outlook et GitLab vers les CSV.

    Un second pipeline ecrivait auparavant les memes donnees dans la table
    Activity : chaque source etait appelee deux fois et l'application disposait de
    deux referentiels d'identite. Les CSV sont desormais l'unique source de verite
    pour les traces externes ; la base ne conserve que ce que l'application produit
    (comptes, taches, notes, fraicheur des synchros).

    Les parametres project/since/until sont conserves pour la compatibilite de
    l'API mais ne sont plus utilises : les syncs CSV recuperent l'historique complet.
    """
    results: dict[str, Any] = {}

    for name, fn in (
        ("jira", sync_jira_to_csv),
        ("outlook", sync_outlook_to_csv),
        ("gitlab", sync_gitlab_to_csv),
    ):
        try:
            results[name] = fn()
        except Exception as exc:
            results[name] = {"error": str(exc)}
        _stamp_sync_result(name, results[name])

    # Un nouveau contributeur peut avoir ete decouvert dans employees.csv pendant
    # les syncs ci-dessus : on remet a jour son miroir DB pour qu'il soit tout de
    # suite assignable a une tache/note depuis l'UI.
    results["employees"] = sync_employees_to_db()

    return results


# Utilise par le routeur routers/traces.py pour exposer le statut de synchro au frontend.
def get_sync_statuses() -> list[dict[str, Any]]:
    """Instantane de fraicheur par source, pour l'indicateur live/stale du dashboard."""
    with SessionLocal() as db:
        sources = db.scalars(select(ActivitySource)).all()
        return [
            {
                "source": s.name,
                "last_synced_at": s.last_synced_at.isoformat() if s.last_synced_at else None,
                "status": s.last_sync_status,
                "message": s.last_sync_message,
            }
            for s in sources
        ]
