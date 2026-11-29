from __future__ import annotations

import os
from datetime import datetime
from functools import lru_cache
from pathlib import Path

import pandas as pd

_DATASETS_DIR = Path(os.getenv("DATASETS_DIR", Path(__file__).parents[3] / "datasets"))


# Duree maximale pendant laquelle un ticket sans date de fin reste considere
# comme "actif". Au-dela, il est traite comme abandonne plutot qu'en cours.
STALE_TICKET_DAYS = 90


# Charge et nettoie jira_enterprise.csv : comble les dates de fin manquantes
# pour eviter qu'un ticket ancien sans cloture ne gonfle indefiniment la charge.
def _load_jira() -> pd.DataFrame:
    path = _DATASETS_DIR / "jira_enterprise.csv"
    df = pd.read_csv(path, parse_dates=["created_date", "started_date", "completed_date"])

    # Un ticket sans date de fin etait auparavant borne a 2030-12-31 : il restait
    # donc "actif" tous les jours, indefiniment. Un ticket ouvert en 2021 gonflait
    # ainsi la charge de son assigne encore en 2026. On borne desormais sa duree
    # de vie a STALE_TICKET_DAYS apres son demarrage (a defaut, sa creation).
    base = df["started_date"].fillna(df["created_date"])
    fallback = base + pd.Timedelta(days=STALE_TICKET_DAYS)
    df["completed_date"] = df["completed_date"].fillna(fallback)

    # Les tickets sans aucune date exploitable sont ecartes du calcul de charge.
    df["completed_date"] = df["completed_date"].fillna(df["created_date"])
    return df


# Charge outlook_enterprise.csv et convertit les colonnes de dates/horaires.
def _load_outlook() -> pd.DataFrame:
    path = _DATASETS_DIR / "outlook_enterprise.csv"
    df = pd.read_csv(path)
    df["start_datetime"] = pd.to_datetime(df["start_datetime"])
    df["end_datetime"]   = pd.to_datetime(df["end_datetime"])
    df["date"]           = df["start_datetime"].dt.date
    return df


# Charge gitlab_enterprise.csv et derive la date/le username depuis l'email auteur.
def _load_gitlab() -> pd.DataFrame:
    path = _DATASETS_DIR / "gitlab_enterprise.csv"
    df = pd.read_csv(path)
    df["created_at"] = pd.to_datetime(df["created_at"], utc=True).dt.tz_localize(None)
    df["date"]       = df["created_at"].dt.date
    df["username"]   = df["author_email"].str.split("@").str[0]
    return df


# Point d'acces principal aux donnees Jira, mis en cache (invalide via
# get_jira.cache_clear() par csv_sync.py apres chaque synchro).
@lru_cache(maxsize=1)
def get_jira() -> pd.DataFrame:
    return _load_jira()


# Point d'acces principal aux donnees Outlook, mis en cache (invalide par csv_sync.py).
@lru_cache(maxsize=1)
def get_outlook() -> pd.DataFrame:
    return _load_outlook()


# Point d'acces principal aux donnees GitLab, mis en cache (invalide par csv_sync.py).
@lru_cache(maxsize=1)
def get_gitlab() -> pd.DataFrame:
    return _load_gitlab()


# Liste triee de tous les employes connus (union Jira assignees + auteurs GitLab).
def all_employees() -> list[str]:
    jira   = get_jira()
    gitlab = get_gitlab()
    return sorted(set(
        jira["assignee"].dropna().unique().tolist() +
        gitlab["username"].unique().tolist()
    ))
