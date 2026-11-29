import httpx
import os
import json
from datetime import datetime
from typing import List, Dict, Any, Optional
from dataclasses import dataclass
from pathlib import Path

# Configuration de connexion a Microsoft Graph (token delegue ou app-only).
@dataclass(frozen=True)
class OutlookConfig:
    access_token: str = ""
    # App-only (client credentials) auth — auto-refreshes, no manual token pasting.
    # Requires an Azure AD app registration with Application permission
    # Calendars.Read (admin-consented) on Microsoft Graph.
    tenant_id: str = ""
    client_id: str = ""
    client_secret: str = ""
    user_id: str = ""  # mailbox to read (UPN or object id) — app-only can't use /me

# Construit la configuration Outlook depuis les variables d'environnement (.env).
def load_outlook_config() -> OutlookConfig:
    return OutlookConfig(
        access_token=os.getenv("OUTLOOK_ACCESS_TOKEN", ""),
        tenant_id=os.getenv("OUTLOOK_TENANT_ID", ""),
        client_id=os.getenv("OUTLOOK_CLIENT_ID", ""),
        client_secret=os.getenv("OUTLOOK_CLIENT_SECRET", ""),
        user_id=os.getenv("OUTLOOK_USER_ID", ""),
    )

# Client pour l'API Microsoft Graph (calendrier Outlook). Utilise par
# csv_sync.sync_outlook_to_csv() pour alimenter outlook_enterprise.csv.
class OutlookClient:
    # Initialise le client avec une config explicite ou celle de l'environnement.
    def __init__(self, config: Optional[OutlookConfig] = None):
        self.config = config or load_outlook_config()

    # Indique si l'authentification app-only (client credentials) est disponible.
    def _app_only_configured(self) -> bool:
        c = self.config
        return bool(c.tenant_id and c.client_id and c.client_secret and c.user_id)

    # Obtient un token d'acces app-only via MSAL (Azure AD), sans intervention manuelle.
    def _acquire_app_only_token(self) -> str:
        import msal

        app = msal.ConfidentialClientApplication(
            self.config.client_id,
            authority=f"https://login.microsoftonline.com/{self.config.tenant_id}",
            client_credential=self.config.client_secret,
        )
        result = app.acquire_token_for_client(scopes=["https://graph.microsoft.com/.default"])
        if "access_token" not in result:
            raise ValueError(
                "Failed to acquire Outlook app-only token: "
                f"{result.get('error')}: {result.get('error_description')}"
            )
        return result["access_token"]

    # Recupere les reunions des 180 derniers jours pour un seul utilisateur fictif
    # ("Badr Zitouni"), sans les participants. Non utilise par le pipeline CSV
    # (voir get_calendar_events_raw pour ca) ; sert au script autonome en bas de fichier.
    def get_detailed_traces(self) -> List[Dict[str, Any]]:
        app_only = self._app_only_configured()

        if app_only:
            access_token = self._acquire_app_only_token()
            calendar_path = f"/users/{self.config.user_id}/calendar"
        elif self.config.access_token:
            access_token = self.config.access_token
            calendar_path = "/me/calendar"
        else:
            print(
                "ERROR: Outlook not configured — set OUTLOOK_TENANT_ID/CLIENT_ID/CLIENT_SECRET/USER_ID "
                "(auto-refreshing app-only auth) or OUTLOOK_ACCESS_TOKEN (short-lived dev token) in your .env file."
            )
            return []

        # Dynamic range: last 180 days up to today
        from datetime import datetime, timezone, timedelta
        now = datetime.now(timezone.utc)
        start_dt = now - timedelta(days=180)
        start_date = start_dt.strftime("%Y-%m-%dT00:00:00Z")
        end_date = now.strftime("%Y-%m-%dT23:59:59Z")

        print(f"Fetching Outlook meetings from {start_date} to {end_date}...")

        url = (
            f"https://graph.microsoft.com/v1.0{calendar_path}/calendarView"
            f"?startDateTime={start_date}&endDateTime={end_date}"
        )
        headers = {
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json",
            "Prefer": 'outlook.timezone="W. Europe Standard Time"'
        }

        detailed_traces = []
        try:
            with httpx.Client(headers=headers, timeout=30.0) as client:
                response = client.get(url)

                if response.status_code == 401:
                    if app_only:
                        raise ValueError("Outlook app-only auth rejected — check tenant/client credentials and admin consent for Calendars.Read")
                    raise ValueError("Outlook token expired — get a fresh one from Graph Explorer and update OUTLOOK_ACCESS_TOKEN in .env")
                elif response.status_code != 200:
                    raise ValueError(f"Outlook API error {response.status_code}: {response.text[:300]}")

                events = response.json().get("value", [])
                print(f"Successfully connected! API returned {len(events)} events.")

                for event in events:
                    detailed_traces.append({
                        "member_name": "Badr Zitouni",
                        "action_type": "Calendar Meeting",
                        "issue_id": event.get("id")[:10],
                        "issue_summary": event.get("subject"),
                        "timestamp": event.get("start", {}).get("dateTime"),
                        "details": f"Meeting: {event.get('subject')} | Location: {event.get('location', {}).get('displayName', 'N/A')}"
                    })
        except ValueError:
            raise
        except Exception as e:
            raise ValueError(f"Outlook request failed: {e}") from e

        # Sort from newest to oldest
        detailed_traces.sort(key=lambda x: x['timestamp'], reverse=True)
        return detailed_traces

    # Appelle l'API GitLab/Graph "/me" pour resoudre l'identite reelle du token delegue.
    def _get_me(self, access_token: str) -> tuple[str, str]:
        """Resolve the real (mail, displayName) of the delegated token's owner,
        so opaque organizer proxy addresses can be normalized back to it."""
        try:
            with httpx.Client(timeout=15.0) as client:
                r = client.get(
                    "https://graph.microsoft.com/v1.0/me",
                    headers={"Authorization": f"Bearer {access_token}"},
                )
                if r.status_code != 200:
                    return "", ""
                me = r.json()
                email = me.get("mail") or me.get("userPrincipalName") or ""
                return email, me.get("displayName") or ""
        except Exception:
            return "", ""

    # Appele par csv_sync.sync_outlook_to_csv() pour synchroniser outlook_enterprise.csv.
    def get_calendar_events_raw(self, days_back: int | None = None) -> List[Dict[str, Any]]:
        """Fetch full raw calendar events (organizer, attendees, start/end,
        location) for the configured mailbox — matching the
        outlook_enterprise.csv schema. Unlike get_detailed_traces() (which
        hardcodes a single member name and drops attendees), this returns
        the real organizer + attendee list for each event.
        """
        app_only = self._app_only_configured()
        if app_only:
            access_token = self._acquire_app_only_token()
            calendar_path = f"/users/{self.config.user_id}/calendar"
            self_email, self_name = self.config.user_id, ""
        elif self.config.access_token:
            access_token = self.config.access_token
            calendar_path = "/me/calendar"
            self_email, self_name = self._get_me(access_token)
        else:
            return []

        from datetime import datetime, timezone, timedelta
        # Fenetre de recuperation : doit couvrir tout l'historique voulu.
        # Une fenetre trop courte tronque silencieusement les mois anciens.
        if days_back is None:
            days_back = int(os.getenv("OUTLOOK_SYNC_DAYS_BACK", "400"))
        now = datetime.now(timezone.utc)
        start_dt = now - timedelta(days=days_back)
        start_date = start_dt.strftime("%Y-%m-%dT00:00:00Z")
        end_date = now.strftime("%Y-%m-%dT23:59:59Z")

        url = (
            f"https://graph.microsoft.com/v1.0{calendar_path}/calendarView"
            f"?startDateTime={start_date}&endDateTime={end_date}&$top=100"
        )
        headers = {
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json",
            "Prefer": 'outlook.timezone="UTC"',
        }

        events_out: List[Dict[str, Any]] = []
        try:
            with httpx.Client(headers=headers, timeout=30.0) as client:
                while url:
                    response = client.get(url)
                    if response.status_code == 401:
                        raise ValueError("Outlook token expired or invalid — refresh OUTLOOK_ACCESS_TOKEN.")
                    if response.status_code != 200:
                        raise ValueError(f"Outlook API error {response.status_code}: {response.text[:300]}")

                    data = response.json()
                    for event in data.get("value", []):
                        organizer = (event.get("organizer") or {}).get("emailAddress") or {}
                        org_email = organizer.get("address") or ""
                        org_name = organizer.get("name") or ""
                        # Personal/consumer Microsoft accounts sometimes expose an opaque
                        # proxy address ("outlook_xxxx@...") instead of the real email for
                        # self-organized events — fall back to the authenticated user's
                        # real identity in that case so it resolves consistently elsewhere.
                        if self_email and (not org_email or org_email.lower().startswith("outlook_")):
                            org_email, org_name = self_email, (self_name or org_name)
                        attendee_emails = [
                            ((a.get("emailAddress") or {}).get("address") or "")
                            for a in (event.get("attendees") or [])
                        ]
                        events_out.append({
                            "subject":         event.get("subject") or "",
                            "organizer_email": org_email,
                            "organizer_name":  org_name,
                            "attendee_emails": [e for e in attendee_emails if e],
                            "start":           (event.get("start") or {}).get("dateTime") or "",
                            "end":             (event.get("end") or {}).get("dateTime") or "",
                            "location":        (event.get("location") or {}).get("displayName") or "",
                        })
                    url = data.get("@odata.nextLink")
        except ValueError:
            raise
        except Exception as e:
            raise ValueError(f"Outlook request failed: {e}") from e

        return events_out

# ... existing code ...

# ... existing code ...
# ... existing imports ...

# ... existing code ...
# Script de test manuel (execution directe du fichier) : verifie le token Outlook
# et exporte un extrait des traces dans outlook_detailed_traces.json.
if __name__ == "__main__":
    from dotenv import load_dotenv
    from pathlib import Path
    import os

    # 1. Direct path to .env
    env_path = Path("C:/Users/Moi/pfe-assistant-charge/.env")
    load_dotenv(dotenv_path=env_path)

    # 2. Manual Fallback: Read file line by line if load_dotenv fails
    token = os.getenv("OUTLOOK_ACCESS_TOKEN")
    if not token and env_path.exists():
        with open(env_path, "r", encoding="utf-8") as f:
            for line in f:
                if line.startswith("OUTLOOK_ACCESS_TOKEN="):
                    token = line.strip().split("=", 1)[1]
                    break

    # 3. Initialize Client
    if token:
        config = OutlookConfig(access_token=token)
        client = OutlookClient(config=config)
        print(f"Token found! Length: {len(token)}")
    else:
        print(f"ERROR: Could not find OUTLOOK_ACCESS_TOKEN in {env_path}")
        client = OutlookClient()

    traces = client.get_detailed_traces()

    output = {
        "person_id": "badr.zitouni",
        "generated_at": datetime.utcnow().isoformat() + "Z",
        "outlook_traces": traces
    }

    save_path = Path(__file__).resolve().parents[2] / "outlook_detailed_traces.json"
    with open(save_path, "w", encoding='utf-8') as f:
        json.dump(output, f, indent=2)

    print(f"SUCCESS! Found {len(traces)} traces. File saved at: {save_path}")
