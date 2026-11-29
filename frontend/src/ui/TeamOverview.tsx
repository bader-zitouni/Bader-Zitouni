import React from "react";
import { IconTeam, IconChart, IconClock, IconFire, IconTrophy, IconMedal } from "./Icons";

const API_BASE = (import.meta as any).env?.VITE_API_BASE_URL ?? "http://127.0.0.1:8000";

type SourceMap = Record<string, number>;

type AlertLevel = {
  level: "overloaded" | "high" | "normal" | "low";
  label: string;
  color: string;
};

type Member = {
  resource_id: number;
  label: string;
  full_name?: string;
  team?: string;
  is_lead?: boolean;
  total_activities: number;
  total_minutes: number;
  active_days: number;
  work_days: number;
  avg_min_per_day: number;
  by_source: SourceMap;
  alert: AlertLevel;
};

type Overview = {
  month: string;
  work_days: number;
  members: Member[];
};

// Calcule un score de productivité pondéré par source (GitLab pèse le plus lourd, puis Jira, puis Outlook)
function devScore(m: Member): number {
  const gl = m.by_source["gitlab"] ?? 0;
  const ji = m.by_source["jira"] ?? 0;
  const ou = m.by_source["outlook"] ?? 0;
  return gl * 3 + ji * 2 + ou * 0.5;
}

// Ramène les scores bruts sur une échelle 0-100 relative au meilleur membre de l'équipe
function normalizeScores(members: Member[]): Map<number, number> {
  const raw = members.map(m => devScore(m));
  const max = Math.max(...raw, 1);
  return new Map(members.map((m, i) => [m.resource_id, Math.round((raw[i] / max) * 100)]));
}

// Formate une durée en minutes en texte "Xh Ym" ou "Ym"
function fmtDuration(mins: number) {
  if (mins >= 60) { const h = Math.floor(mins / 60); const r = mins % 60; return r ? `${h}h ${r}m` : `${h}h`; }
  return `${mins}m`;
}

const SRC_COLOR: Record<string, string> = { gitlab: "#6B4FBB", jira: "#FA7343", outlook: "#0078D4" };
const ALERT_COLOR: Record<string, string> = { overloaded: "#dc2626", high: "#d97706", normal: "#059669", low: "#94a3b8" };

type SortKey = "rank" | "score" | "activities" | "gitlab" | "jira" | "outlook" | "active_days" | "time" | "workload";

/**
 * Vue "Équipe" : classement des membres par score de productivité (table triable ou cartes).
 * Charge les données agrégées depuis /ai/csv-overview (backend/app/routers/ai_calendar.py)
 * pour un mois donné, avec navigation mois précédent/suivant.
 * @param token Jeton d'authentification Bearer utilisé pour l'appel API.
 */
export const TeamOverview: React.FC<{ token: string }> = ({ token }) => {
  const today = new Date();
  const [month,    setMonth]    = React.useState(`${today.getFullYear()}-${String(today.getMonth() + 1).padStart(2, "0")}`);
  const [overview, setOverview] = React.useState<Overview | null>(null);
  const [loading,  setLoading]  = React.useState(false);
  const [error,    setError]    = React.useState<string | null>(null);
  const [view,     setView]     = React.useState<"table" | "cards">("table");
  const [sortKey,  setSortKey]  = React.useState<SortKey>("score");
  const [sortAsc,  setSortAsc]  = React.useState(false);

  const auth = { Authorization: `Bearer ${token}` };

  // Charge la vue d'ensemble de l'équipe (membres, activités, scores) pour le mois sélectionné
  const load = React.useCallback(async () => {
    setLoading(true); setError(null);
    try {
      const r = await fetch(`${API_BASE}/ai/csv-overview?month=${month}`, { headers: auth });
      if (!r.ok) throw new Error();
      setOverview(await r.json());
    } catch { setError("Impossible de charger les données d'équipe."); }
    finally { setLoading(false); }
  }, [month, token]);

  React.useEffect(() => { void load(); }, [load]);

  // Navigue vers le mois précédent/suivant (delta en mois) et déclenche un nouveau chargement
  const changeMonth = (delta: number) => {
    const [y, mo] = month.split("-").map(Number);
    const d = new Date(y, mo - 1 + delta, 1);
    setMonth(`${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`);
  };

  const monthLabel = overview
    ? new Date(overview.month + "-02").toLocaleDateString("fr-FR", { month: "long", year: "numeric" })
    : "…";

  const members = overview?.members ?? [];
  const scores  = normalizeScores(members);

  // Change la colonne de tri active, ou inverse l'ordre si on reclique sur la même colonne
  const handleSort = (key: SortKey) => {
    if (sortKey === key) setSortAsc(a => !a);
    else { setSortKey(key); setSortAsc(false); }
  };

  // Trie les membres selon la colonne et le sens sélectionnés (score, activités par source, charge, etc.)
  const sorted = [...members].sort((a, b) => {
    let av = 0, bv = 0;
    switch (sortKey) {
      case "score":       av = scores.get(a.resource_id) ?? 0; bv = scores.get(b.resource_id) ?? 0; break;
      case "activities":  av = a.total_activities;              bv = b.total_activities;              break;
      case "gitlab":      av = a.by_source["gitlab"] ?? 0;     bv = b.by_source["gitlab"] ?? 0;     break;
      case "jira":        av = a.by_source["jira"] ?? 0;       bv = b.by_source["jira"] ?? 0;       break;
      case "outlook":     av = a.by_source["outlook"] ?? 0;    bv = b.by_source["outlook"] ?? 0;    break;
      case "active_days": av = a.active_days;                  bv = b.active_days;                  break;
      case "time":        av = a.total_minutes;                bv = b.total_minutes;                break;
      case "workload":    av = a.avg_min_per_day;              bv = b.avg_min_per_day;              break;
      default:            return 0;
    }
    return sortAsc ? av - bv : bv - av;
  });

  const totalMembers = members.length;
  const totalAct     = members.reduce((s, m) => s + m.total_activities, 0);
  const avgLoad      = members.length ? Math.round(members.reduce((s, m) => s + m.avg_min_per_day, 0) / members.length) : 0;
  const overloaded   = members.filter(m => m.alert.level === "overloaded").length;
  const topMember    = sorted[0];

  // Compte le nombre de membres par niveau d'alerte de charge (surcharge, élevée, normale, faible)
  const alertCounts = members.reduce((acc, m) => {
    acc[m.alert.level] = (acc[m.alert.level] ?? 0) + 1;
    return acc;
  }, {} as Record<string, number>);

  // Sous-composant : en-tête de colonne cliquable pour trier le tableau, avec indicateur visuel du sens
  const ThBtn: React.FC<{ k: SortKey; children: React.ReactNode }> = ({ k, children }) => (
    <th
      className={`ranking-th ranking-th--right ranking-th--sortable${sortKey === k ? " ranking-th--active" : ""}`}
      onClick={() => handleSort(k)}
    >
      {children} {sortKey === k ? (sortAsc ? "↑" : "↓") : <span style={{ opacity: 0.3 }}>↕</span>}
    </th>
  );

  return (
    <div className="team-page">

      {/* ── Page header ── */}
      <div className="tp-header">
        <div>
          <h2 className="tp-header__title">Vue Équipe</h2>
          <p className="tp-header__sub">Classement et performance de l'équipe — {monthLabel}</p>
        </div>
        <div style={{ display: "flex", alignItems: "center", gap: "0.75rem" }}>
          <div className="month-nav">
            <button className="month-nav__btn" onClick={() => changeMonth(-1)}>‹</button>
            <span className="month-nav__label">{monthLabel}</span>
            <button className="month-nav__btn" onClick={() => changeMonth(1)}>›</button>
          </div>
          <div className="view-toggle">
            <button className={`view-toggle__btn${view === "table" ? " active" : ""}`} onClick={() => setView("table")}>☰ Tableau</button>
            <button className={`view-toggle__btn${view === "cards" ? " active" : ""}`} onClick={() => setView("cards")}>⊞ Cartes</button>
          </div>
          <button className="refresh-btn" onClick={load} disabled={loading}>{loading ? "…" : "⟳"}</button>
        </div>
      </div>

      {error && <div className="error">{error}</div>}

      {/* ── KPI cards ── */}
      <div className="team-kpi-row">
        <div className="team-kpi-card">
          <div className="team-kpi-card__icon" style={{ background: "#eff6ff", color: "#2563eb" }}><IconTeam size={17} /></div>
          <div className="team-kpi-card__body">
            <div className="team-kpi-card__val">{totalMembers}</div>
            <div className="team-kpi-card__lbl">Membres actifs</div>
          </div>
        </div>
        <div className="team-kpi-card">
          <div className="team-kpi-card__icon" style={{ background: "#f0fdf4", color: "#059669" }}><IconChart size={17} /></div>
          <div className="team-kpi-card__body">
            <div className="team-kpi-card__val">{totalAct.toLocaleString()}</div>
            <div className="team-kpi-card__lbl">Activités totales</div>
          </div>
        </div>
        <div className="team-kpi-card">
          <div className="team-kpi-card__icon" style={{ background: "#fefce8", color: "#ca8a04" }}><IconClock size={17} /></div>
          <div className="team-kpi-card__body">
            <div className="team-kpi-card__val">{fmtDuration(avgLoad)}</div>
            <div className="team-kpi-card__lbl">Charge moy. / jour</div>
          </div>
        </div>
        <div className="team-kpi-card">
          <div className="team-kpi-card__icon" style={{ background: overloaded > 0 ? "#fff1f2" : "#f0fdf4", color: overloaded > 0 ? "#dc2626" : "#059669" }}><IconFire size={17} /></div>
          <div className="team-kpi-card__body">
            <div className="team-kpi-card__val" style={{ color: overloaded > 0 ? "#dc2626" : undefined }}>{overloaded}</div>
            <div className="team-kpi-card__lbl">Surcharge détectée</div>
          </div>
        </div>
        {topMember && (
          <div className="team-kpi-card">
            <div className="team-kpi-card__icon" style={{ background: "#fdf9e8", color: "#854d0e" }}><IconTrophy size={17} /></div>
            <div className="team-kpi-card__body">
              <div className="team-kpi-card__val" style={{ fontSize: "1rem" }}>{topMember.label}</div>
              <div className="team-kpi-card__lbl">Top performer · {scores.get(topMember.resource_id) ?? 0}/100</div>
            </div>
          </div>
        )}
      </div>

      {/* ── Alert distribution ── */}
      {Object.keys(alertCounts).length > 0 && (
        <div className="alert-summary" style={{ marginBottom: "1.5rem" }}>
          {(["overloaded", "high", "normal", "low"] as const).map(level => {
            const labels: Record<string, string> = { overloaded: "Surcharge", high: "Charge haute", normal: "Normal", low: "Faible" };
            return alertCounts[level] ? (
              <span key={level} className="alert-pill" style={{ background: ALERT_COLOR[level] + "18", color: ALERT_COLOR[level], border: `1px solid ${ALERT_COLOR[level]}33` }}>
                {alertCounts[level]} {labels[level]}
              </span>
            ) : null;
          })}
        </div>
      )}

      {/* ── TABLE VIEW ── */}
      {view === "table" && (
        <div className="ranking-table-card">
          {loading && <div className="muted" style={{ padding: "2rem", textAlign: "center" }}>Chargement du classement…</div>}
          {!loading && sorted.length === 0 && <div className="muted" style={{ padding: "2rem", textAlign: "center" }}>Aucune donnée disponible pour ce mois.</div>}
          {!loading && sorted.length > 0 && (
            <table className="ranking-table">
              <thead>
                <tr>
                  <th className="ranking-th ranking-th--rank">#</th>
                  <th className="ranking-th" style={{ minWidth: 160 }}>Employé</th>
                  <ThBtn k="score">Dev Score</ThBtn>
                  <ThBtn k="gitlab"><span style={{ color: SRC_COLOR.gitlab }}>⬡</span> GitLab</ThBtn>
                  <ThBtn k="jira"><span style={{ color: SRC_COLOR.jira }}>◈</span> Jira</ThBtn>
                  <ThBtn k="outlook"><span style={{ color: SRC_COLOR.outlook }}>✉</span> Outlook</ThBtn>
                  <ThBtn k="active_days">Jours actifs</ThBtn>
                  <ThBtn k="time">Temps tracé</ThBtn>
                  <ThBtn k="workload">Charge</ThBtn>
                  <th className="ranking-th" style={{ textAlign: "center" }}>Statut</th>
                </tr>
              </thead>
              <tbody>
                {sorted.map((m, i) => {
                  const sc    = scores.get(m.resource_id) ?? 0;
                  const rank  = i + 1;
                  const wlPct = Math.min(100, Math.round((m.avg_min_per_day / 480) * 100));
                  const acColor = ALERT_COLOR[m.alert.level] ?? "#94a3b8";
                  return (
                    <tr key={m.resource_id} className={`ranking-row${rank <= 3 ? " ranking-row--top" : ""}`}>
                      <td className="ranking-td ranking-td--rank">
                        {rank <= 3
                          ? <span className="rank-badge"><IconMedal rank={rank as 1 | 2 | 3} size={20} /></span>
                          : <span className="rank-num">{rank}</span>}
                      </td>
                      <td className="ranking-td">
                        <div className="ranking-member">
                          <div className="ranking-avatar" style={{ background: `hsl(${(m.resource_id * 47) % 360}, 55%, 55%)` }}>
                            {(m.full_name ?? m.label)[0]?.toUpperCase() ?? "?"}
                          </div>
                          <div>
                            <div className="ranking-name">{m.full_name ?? m.label}</div>
                            {m.team && <div style={{ fontSize: "0.72rem", color: "#94a3b8" }}>{m.team}{m.is_lead ? " · Lead" : ""}</div>}
                          </div>
                        </div>
                      </td>
                      <td className="ranking-td ranking-td--right">
                        <div className="score-cell">
                          <span className="score-val" style={{ color: sc >= 75 ? "#059669" : sc >= 40 ? "#d97706" : "#94a3b8" }}>{sc}</span>
                          <div className="score-bar-track">
                            <div className="score-bar-fill" style={{ width: `${sc}%`, background: sc >= 75 ? "#059669" : sc >= 40 ? "#d97706" : "#94a3b8" }} />
                          </div>
                        </div>
                      </td>
                      <td className="ranking-td ranking-td--right" style={{ color: SRC_COLOR.gitlab, fontWeight: 600 }}>{m.by_source["gitlab"] ?? 0}</td>
                      <td className="ranking-td ranking-td--right" style={{ color: SRC_COLOR.jira,   fontWeight: 600 }}>{m.by_source["jira"]   ?? 0}</td>
                      <td className="ranking-td ranking-td--right" style={{ color: SRC_COLOR.outlook, fontWeight: 600 }}>{m.by_source["outlook"] ?? 0}</td>
                      <td className="ranking-td ranking-td--right">
                        <span>{m.active_days}</span>
                        <span className="muted" style={{ fontSize: "0.75rem" }}>/{overview?.work_days ?? "?"}</span>
                      </td>
                      <td className="ranking-td ranking-td--right">{fmtDuration(m.total_minutes)}</td>
                      <td className="ranking-td ranking-td--right">
                        <div className="mini-wl-bar">
                          <div className="mini-wl-fill" style={{ width: `${wlPct}%`, background: acColor }} />
                        </div>
                        <span className="muted" style={{ fontSize: "0.72rem" }}>{wlPct}%</span>
                      </td>
                      <td className="ranking-td" style={{ textAlign: "center" }}>
                        <span className="status-badge" style={{ background: acColor + "18", color: acColor, border: `1px solid ${acColor}33` }}>
                          {m.alert.label}
                        </span>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          )}
        </div>
      )}

      {/* ── CARDS VIEW ── */}
      {view === "cards" && (
        <div className="team-cards-grid">
          {loading && <div className="muted">Chargement…</div>}
          {sorted.map((m, i) => {
            const sc   = scores.get(m.resource_id) ?? 0;
            const rank = i + 1;
            const acColor = ALERT_COLOR[m.alert.level] ?? "#94a3b8";
            return (
              <div key={m.resource_id} className="team-member-card card">
                <div className="tmc-head">
                  <div style={{ position: "relative", display: "inline-block" }}>
                    <div className="ranking-avatar tmc-avatar" style={{ background: `hsl(${(m.resource_id * 47) % 360}, 55%, 55%)` }}>
                      {(m.full_name ?? m.label)[0]?.toUpperCase() ?? "?"}
                    </div>
                    {rank <= 3 && <span className="member-rank-badge"><IconMedal rank={rank as 1 | 2 | 3} size={18} /></span>}
                  </div>
                  <div style={{ flex: 1 }}>
                    <div className="tmc-name">{m.full_name ?? m.label}</div>
                    {m.team && <div style={{ fontSize: "0.72rem", color: "#94a3b8", marginBottom: "0.2rem" }}>{m.team}{m.is_lead ? " · Lead" : ""}</div>}
                    <span className="status-badge" style={{ background: acColor + "18", color: acColor, border: `1px solid ${acColor}33` }}>
                      {m.alert.label}
                    </span>
                  </div>
                  <div className="member-score-circle" style={{ borderColor: sc >= 75 ? "#059669" : sc >= 40 ? "#d97706" : "#e2e8f0", color: sc >= 75 ? "#059669" : sc >= 40 ? "#d97706" : "#94a3b8" }}>
                    <span className="member-score-circle__val">{sc}</span>
                    <span className="member-score-circle__lbl">score</span>
                  </div>
                </div>

                <div className="member-kpis" style={{ marginTop: "0.75rem" }}>
                  <div className="member-kpi"><strong>{m.total_activities}</strong><span className="muted">activités</span></div>
                  <div className="member-kpi"><strong>{m.active_days}/{overview?.work_days}</strong><span className="muted">jours</span></div>
                  <div className="member-kpi"><strong>{fmtDuration(m.total_minutes)}</strong><span className="muted">tracé</span></div>
                </div>

                <div className="member-sources" style={{ marginTop: "0.5rem" }}>
                  {(["gitlab", "jira", "outlook"] as const).map(src => (
                    <span key={src} className="member-source-pill" style={{ background: SRC_COLOR[src] + "15", color: SRC_COLOR[src], border: `1px solid ${SRC_COLOR[src]}33` }}>
                      {src} · {m.by_source[src] ?? 0}
                    </span>
                  ))}
                </div>

                <div style={{ marginTop: "0.75rem" }}>
                  <div style={{ display: "flex", justifyContent: "space-between", fontSize: "0.74rem", color: "#94a3b8", marginBottom: 4 }}>
                    <span>Dev Score</span><span>{sc}/100</span>
                  </div>
                  <div className="wl-bar-track">
                    <div className="wl-bar-fill" style={{ width: `${sc}%`, background: sc >= 75 ? "#059669" : sc >= 40 ? "#d97706" : "#94a3b8" }} />
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
};
