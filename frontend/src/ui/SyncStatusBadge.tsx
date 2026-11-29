import React from "react";

const API_BASE = (import.meta as any).env?.VITE_API_BASE_URL ?? "http://127.0.0.1:8000";

type SourceStatus = {
  source: string;
  last_synced_at: string | null;
  status: "ok" | "error" | null;
  message: string | null;
};

const SRC_LABEL: Record<string, string> = { jira: "Jira", gitlab: "GitLab", outlook: "Outlook" };

const STALE_MS = 20 * 60 * 1000; // 2x default 10-min sync interval

// Formate une date ISO en durée relative lisible (ex: "il y a 5 min").
function relativeTime(iso: string | null): string {
  if (!iso) return "jamais";
  const diffMs = Date.now() - new Date(iso).getTime();
  const mins = Math.floor(diffMs / 60000);
  if (mins < 1) return "à l'instant";
  if (mins < 60) return `il y a ${mins} min`;
  const hrs = Math.floor(mins / 60);
  if (hrs < 24) return `il y a ${hrs} h`;
  return `il y a ${Math.floor(hrs / 24)} j`;
}

/**
 * Badge affichant l'état de synchronisation des sources de données
 * (Jira, GitLab, Outlook). Interroge GET /traces/sync-status du backend
 * toutes les 60s. Utilisé dans DashboardLayout.tsx (barre d'en-tête).
 */
export const SyncStatusBadge: React.FC = () => {
  const [sources, setSources] = React.useState<SourceStatus[]>([]);
  const [open, setOpen] = React.useState(false);

  // Récupère l'état courant des sources depuis le backend.
  const fetchStatus = React.useCallback(() => {
    fetch(`${API_BASE}/traces/sync-status`)
      .then(r => r.json())
      .then((d: { sources: SourceStatus[] }) => setSources(d.sources ?? []))
      .catch(() => {});
  }, []);

  React.useEffect(() => {
    fetchStatus();
    const id = setInterval(fetchStatus, 60_000);
    return () => clearInterval(id);
  }, [fetchStatus]);

  const now = Date.now();
  const hasError = sources.some(s => s.status === "error");
  const hasStale = sources.some(s => !s.last_synced_at || (now - new Date(s.last_synced_at).getTime()) > STALE_MS);
  // Sans aucune source, [].some(...) vaut false : l'ancien calcul affichait donc
  // un "Live" vert alors que rien ne se synchronisait (base vide ou API muette).
  // Une liste vide est un probleme, pas un succes.
  const state: "live" | "stale" | "error" =
    hasError ? "error" : sources.length === 0 ? "stale" : hasStale ? "stale" : "live";
  const label = state === "live" ? "Live" : state === "stale" ? "Retard" : "Erreur";

  return (
    <div className="v-sync" onMouseEnter={() => setOpen(true)} onMouseLeave={() => setOpen(false)}>
      <div className={`v-live-badge v-live-badge--${state}`}>
        <span className={`v-live-dot v-live-dot--${state}`} />
        {label}
      </div>
      {open && (
        <div className="v-sync-panel">
          <div className="v-sync-panel__title">Synchronisation automatique</div>
          {sources.length === 0 && <div className="v-sync-row v-sync-row--empty">Aucune source configurée</div>}
          {sources.map(s => (
            <div key={s.source} className="v-sync-row" title={s.status === "error" ? (s.message ?? undefined) : undefined}>
              <span className="v-sync-row__name">{SRC_LABEL[s.source] ?? s.source}</span>
              <span className={`v-sync-row__time v-sync-row__time--${s.status ?? "never"}`}>
                {s.status === "error" ? "Erreur" : relativeTime(s.last_synced_at)}
              </span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
};
