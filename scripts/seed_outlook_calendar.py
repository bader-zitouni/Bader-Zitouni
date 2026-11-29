"""Cree des reunions antidatees (janvier -> septembre 2026) dans le calendrier
Outlook de l'utilisateur authentifie, via Microsoft Graph.

Contrairement a Jira, l'API Graph accepte des dates passees : ce sont donc de
vrais evenements, aux vraies dates, dans le vrai calendrier.

AUCUN participant n'est ajoute volontairement : Graph enverrait une invitation
par email a chaque participant, soit des centaines de mails pour des reunions
deja passees. Seul le calendrier du compte authentifie est peuple.
"""
from __future__ import annotations

import json
import os
import random
import sys
import time
import urllib.error
import urllib.request
from datetime import date, timedelta

SEED = 20260905
random.seed(SEED)

TOKEN = os.environ["OUTLOOK_ACCESS_TOKEN"]
GRAPH = "https://graph.microsoft.com/v1.0/me/events"

START = date(2026, 1, 5)
END   = date(2026, 9, 4)
VACATION = (date(2026, 8, 3), date(2026, 8, 14))

# (sujet, duree_min, poids, lieu)
CATALOG = [
    ("Daily standup equipe",                15, 40, "Teams"),
    ("Sprint planning",                     90,  6, "Salle A"),
    ("Sprint retrospective",                60,  5, "Salle A"),
    ("Backlog grooming",                    45,  6, "Teams"),
    ("Code review session",                 45, 12, "Teams"),
    ("Point d'avancement PFE",              30, 14, "Teams"),
    ("1:1 avec le tuteur",                  30,  8, "Bureau"),
    ("Sync technique backend",              45, 10, "Teams"),
    ("Validation cahier de charges",        60,  3, "Salle B"),
    ("Demo client Vermeg",                  60,  3, "Teams"),
    ("Atelier architecture",                90,  4, "Salle B"),
    ("Revue de sprint",                     60,  5, "Salle A"),
]
SUBJECTS = [c[0] for c in CATALOG]
WEIGHTS  = [c[2] for c in CATALOG]
META     = {c[0]: (c[1], c[3]) for c in CATALOG}


def workdays(a: date, b: date):
    d = a
    while d <= b:
        if d.weekday() < 5:
            yield d
        d += timedelta(days=1)


def post_event(subject: str, start_iso: str, end_iso: str, location: str) -> bool:
    body = json.dumps({
        "subject": subject,
        "start": {"dateTime": start_iso, "timeZone": "UTC"},
        "end":   {"dateTime": end_iso,   "timeZone": "UTC"},
        "location": {"displayName": location},
        # Pas d'attendees : evite l'envoi d'invitations par email.
    }).encode()
    req = urllib.request.Request(GRAPH, data=body, method="POST", headers={
        "Authorization": f"Bearer {TOKEN}",
        "Content-Type": "application/json",
    })
    for attempt in range(5):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.status in (200, 201)
        except urllib.error.HTTPError as e:
            if e.code == 429:                       # throttling Graph
                wait = int(e.headers.get("Retry-After", "5"))
                time.sleep(wait)
                continue
            if e.code == 401:
                print("\nTOKEN EXPIRE - relancer avec un token frais", file=sys.stderr)
                raise SystemExit(2)
            print(f"\n  echec {e.code}: {e.read()[:200]!r}", file=sys.stderr)
            return False
        except Exception:
            time.sleep(2)
    return False


def main() -> None:
    days = [d for d in workdays(START, END) if not (VACATION[0] <= d <= VACATION[1])]
    created = failed = 0

    for i, d in enumerate(days):
        # ~10% de journees sans aucune reunion
        if random.random() < 0.10:
            continue
        n = random.choices([1, 2, 3, 4], weights=[28, 40, 24, 8])[0]

        slots = sorted(random.sample(range(9 * 60, 17 * 60, 30), n))
        used_subjects = set()
        for minute in slots:
            subject = random.choices(SUBJECTS, weights=WEIGHTS)[0]
            if subject in used_subjects:
                continue                    # pas deux fois la meme reunion le meme jour
            used_subjects.add(subject)
            dur, loc = META[subject]
            s = f"{d.isoformat()}T{minute//60:02d}:{minute%60:02d}:00"
            e_min = minute + dur
            e = f"{d.isoformat()}T{e_min//60:02d}:{e_min%60:02d}:00"
            if post_event(subject, s, e, loc):
                created += 1
            else:
                failed += 1
            time.sleep(0.12)                # marge vis-a-vis du throttling Graph

        if (i + 1) % 20 == 0:
            print(f"  {i+1}/{len(days)} jours traites - {created} reunions creees", flush=True)

    print(f"\nTermine : {created} reunions creees, {failed} echecs")


if __name__ == "__main__":
    main()
