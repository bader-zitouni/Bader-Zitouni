import React from "react";
import { IconAI, IconWarning, IconMedal } from "./Icons";

const API_BASE = (import.meta as any).env?.VITE_API_BASE_URL ?? "http://127.0.0.1:8000";

/* ── Types ── */
type PeriodStats = {
  month: string;
  total_activities: number;
  total_minutes: number;
  active_days: number;
  work_days: number;
  by_source: Record<string, number>;
};

type ComparisonData = {
  member: string;
  period1: PeriodStats;
  period2: PeriodStats;
};

type Member  = { id: number; label: string };
type OverviewMember = {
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
  by_source: Record<string, number>;
  alert: { level: string; label: string; color: string };
};
type Overview = { month: string; work_days: number; members: OverviewMember[] };

type AiEmployee = { username: string; first: string; last: string; team: string; is_lead: boolean };

type Mode = "employee" | "team" | "global";

/* ── Helpers ── */
const SRC_COLOR: Record<string, string> = { gitlab: "#6B4FBB", jira: "#FA7343", outlook: "#0078D4" };
const ALERT_COLOR: Record<string, string> = { overloaded: "#dc2626", high: "#d97706", normal: "#059669", low: "#94a3b8" };

// Convertit une clé "YYYY-MM" en libellé mois/année lisible en français.
function fmtMonth(ym: string) {
  try { return new Date(ym + "-02").toLocaleDateString("fr-FR", { month: "long", year: "numeric" }); }
  catch { return ym; }
}

// Formate des minutes en "Xh Ym" pour l'affichage.
function fmtDuration(mins: number) {
  if (mins >= 60) { const h = Math.floor(mins / 60); const r = mins % 60; return r ? `${h}h ${r}m` : `${h}h`; }
  return `${mins}m`;
}

// Variation relative en pourcentage entre deux valeurs (a vs b), avec signe.
function delta(a: number, b: number) {
  if (b === 0) return a > 0 ? "+∞" : "0%";
  const p = Math.round(((a - b) / b) * 100);
  return (p >= 0 ? "+" : "") + p + "%";
}

// Couleur sémantique (vert/rouge/gris) selon que a > b, a < b, ou égal — utilisée pour les deltas.
function deltaColor(a: number, b: number) {
  if (a > b) return "#059669";
  if (a < b) return "#dc2626";
  return "#94a3b8";
}

// Score de développement brut : pondère GitLab (x3) > Jira (x2) > Outlook (x0.5).
function devScore(m: OverviewMember) {
  return (m.by_source["gitlab"] ?? 0) * 3 + (m.by_source["jira"] ?? 0) * 2 + (m.by_source["outlook"] ?? 0) * 0.5;
}

// Normalise les dev scores d'un ensemble de membres sur une échelle 0-100 (relative au max du groupe),
// utilisé pour le classement en mode "Vue Globale".
function normalize(members: OverviewMember[]): Map<number, number> {
  const raw = members.map(m => devScore(m));
  const max = Math.max(...raw, 1);
  return new Map(members.map((m, i) => [m.resource_id, Math.round((raw[i] / max) * 100)]));
}

// Génère un court texte d'analyse (IA/heuristique) résumant l'évolution entre deux périodes
// (hausse/baisse d'activité, progression GitLab/Jira, efficacité) pour le mode "Par Employé".
function trendInsight(p1: PeriodStats, p2: PeriodStats): { text: string; color: string } {
  const act1 = p1.total_activities, act2 = p2.total_activities;
  const eff1 = p1.active_days > 0 ? Math.round(p1.total_activities / p1.active_days) : 0;
  const eff2 = p2.active_days > 0 ? Math.round(p2.total_activities / p2.active_days) : 0;
  const gl1 = p1.by_source["gitlab"] ?? 0, gl2 = p2.by_source["gitlab"] ?? 0;
  const ji1 = p1.by_source["jira"] ?? 0, ji2 = p2.by_source["jira"] ?? 0;

  if (act1 > act2 * 1.2) {
    return { text: `Forte hausse d'activité (+${Math.round(((act1 - act2) / Math.max(act2, 1)) * 100)}%) entre les deux périodes. Employé très engagé ce mois-ci.`, color: "#059669" };
  }
  if (act1 < act2 * 0.8) {
    return { text: `Baisse d'activité notable (${Math.round(((act1 - act2) / Math.max(act2, 1)) * 100)}%). Peut indiquer une période de congé, formation ou sous-charge.`, color: "#d97706" };
  }
  if (gl1 > gl2 * 1.3) {
    return { text: `Forte progression GitLab (+${gl1 - gl2} commits). Le développement a été très actif ce mois-ci.`, color: "#6B4FBB" };
  }
  if (ji1 > ji2 * 1.3) {
    return { text: `Augmentation Jira significative (+${ji1 - ji2} tâches). Charge de travail projet en hausse.`, color: "#FA7343" };
  }
  if (eff1 > eff2) {
    return { text: `Efficacité en hausse : ${eff1} activités/jour actif vs ${eff2}. Performance stable et productive.`, color: "#059669" };
  }
  return { text: `Activité stable entre les deux périodes (${act1} vs ${act2} activités). Charge de travail cohérente.`, color: "#2563eb" };
}

/* ── Stat row component ── */
/**
 * Ligne de comparaison générique : affiche deux valeurs (période 1 vs période 2) sous forme
 * de barres proportionnelles côte à côte, avec le delta en pourcentage si isNum est vrai.
 */
const StatRow: React.FC<{ label: string; v1: number | string; v2: number | string; isNum?: boolean }> = ({ label, v1, v2, isNum }) => {
  const n1 = typeof v1 === "number" ? v1 : parseFloat(String(v1));
  const n2 = typeof v2 === "number" ? v2 : parseFloat(String(v2));
  const max = Math.max(n1, n2, 1);
  const pct1 = Math.round((n1 / max) * 100);
  const pct2 = Math.round((n2 / max) * 100);
  return (
    <div className="cmp-stat-row">
      <div className="cmp-stat-row__label">{label}</div>
      <div className="cmp-stat-row__bars">
        <div className="cmp-bar-side cmp-bar-side--left">
          <span className="cmp-bar-val">{typeof v1 === "number" && !isNum ? fmtDuration(v1) : v1}</span>
          <div className="cmp-bar-track">
            <div className="cmp-bar-fill cmp-bar-fill--p1" style={{ width: `${pct1}%` }} />
          </div>
        </div>
        {isNum && typeof v1 === "number" && typeof v2 === "number" && (
          <span className="cmp-delta" style={{ color: deltaColor(n1, n2) }}>{delta(n1, n2)}</span>
        )}
        <div className="cmp-bar-side cmp-bar-side--right">
          <div className="cmp-bar-track cmp-bar-track--right">
            <div className="cmp-bar-fill cmp-bar-fill--p2" style={{ width: `${pct2}%` }} />
          </div>
          <span className="cmp-bar-val">{typeof v2 === "number" && !isNum ? fmtDuration(v2) : v2}</span>
        </div>
      </div>
    </div>
  );
};

/* ── Main component ── */
/**
 * Page "Comparaison" : compare deux périodes selon trois modes (par employé, par équipe,
 * vue globale/leaderboard). Consomme /ai/employees, /ai/csv-comparison et /ai/csv-overview
 * (backend/app/routers/ai_calendar.py). Rendue dans l'onglet "compare" de DashboardLayout.tsx.
 */
export const ComparisonPanel: React.FC<{ token: string }> = ({ token }) => {
  const today = new Date();
  const prevMonth = new Date(today.getFullYear(), today.getMonth() - 1, 1);

  const [mode,     setMode]     = React.useState<Mode>("employee");
  const [members,  setMembers]  = React.useState<Member[]>([]);
  const [member,   setMember]   = React.useState("");
  const [month1,   setMonth1]   = React.useState(`${prevMonth.getFullYear()}-${String(prevMonth.getMonth() + 1).padStart(2, "0")}`);
  const [month2,   setMonth2]   = React.useState(`${today.getFullYear()}-${String(today.getMonth() + 1).padStart(2, "0")}`);
  const [cmpData,  setCmpData]  = React.useState<ComparisonData | null>(null);
  const [ov1,      setOv1]      = React.useState<Overview | null>(null);
  const [ov2,      setOv2]      = React.useState<Overview | null>(null);
  const [aiEmps,   setAiEmps]   = React.useState<AiEmployee[]>([]);
  const [loading,  setLoading]  = React.useState(false);
  const [error,    setError]    = React.useState<string | null>(null);

  const auth = { Authorization: `Bearer ${token}` };

  /* Load members list from real CSV employees */
  React.useEffect(() => {
    fetch(`${API_BASE}/ai/employees`, { headers: auth }).then(r => r.json())
      .then((rows: AiEmployee[]) => {
        const m: Member[] = rows.map((e, i) => ({ id: i, label: e.username }));
        setMembers(m);
        if (m.length) setMember(m[0].label);
      })
      .catch(() => {});
  }, [token]);

  /* Load AI employees for team mapping */
  React.useEffect(() => {
    fetch(`${API_BASE}/ai/employees`, { headers: auth }).then(r => r.json())
      .then(d => setAiEmps(Array.isArray(d) ? d : []))
      .catch(() => {});
  }, [token]);

  /* Load comparison data */
  // Charge la comparaison des statistiques d'un employé entre month1 et month2.
  const loadEmployee = React.useCallback(async () => {
    if (!member) return;
    setLoading(true); setError(null);
    try {
      const url = `${API_BASE}/ai/csv-comparison?member=${encodeURIComponent(member)}&month1=${month1}&month2=${month2}`;
      const r   = await fetch(url, { headers: auth });
      if (!r.ok) throw new Error();
      setCmpData(await r.json());
    } catch { setError("Impossible de charger la comparaison."); }
    finally { setLoading(false); }
  }, [member, month1, month2, token]);

  // Charge en parallèle les vues d'ensemble (tous employés) des deux périodes,
  // utilisées par les modes "Par Équipe" et "Vue Globale".
  const loadOverviews = React.useCallback(async () => {
    setLoading(true); setError(null);
    try {
      const [r1, r2] = await Promise.all([
        fetch(`${API_BASE}/ai/csv-overview?month=${month1}`, { headers: auth }),
        fetch(`${API_BASE}/ai/csv-overview?month=${month2}`, { headers: auth }),
      ]);
      if (!r1.ok || !r2.ok) throw new Error();
      const [d1, d2] = await Promise.all([r1.json(), r2.json()]);
      setOv1(d1); setOv2(d2);
    } catch { setError("Impossible de charger les données d'équipe."); }
    finally { setLoading(false); }
  }, [month1, month2, token]);

  // Déclenche le chargement adapté au mode actif dès qu'il change.
  React.useEffect(() => {
    if (mode === "employee") void loadEmployee();
    else void loadOverviews();
  }, [mode, loadEmployee, loadOverviews]);

  /* Team grouping logic — members from csv-overview already have .team field */
  // Table de correspondance username → équipe, construite depuis /ai/employees
  // (fallback utilisé quand un membre de csv-overview n'a pas de champ .team).
  const teamMap = React.useMemo(() => {
    const map = new Map<string, string>(); // username → team
    for (const e of aiEmps) map.set(e.username.toLowerCase(), e.team);
    return map;
  }, [aiEmps]);

  // Regroupe une liste de membres par équipe (mode "Par Équipe").
  function groupByTeam(members: OverviewMember[]): Map<string, OverviewMember[]> {
    const map = new Map<string, OverviewMember[]>();
    for (const m of members) {
      const team = m.team ?? teamMap.get(m.label.toLowerCase()) ?? "Autres";
      const arr  = map.get(team) ?? [];
      arr.push(m);
      map.set(team, arr);
    }
    return map;
  }

  // Agrège les statistiques (activités, minutes, jours actifs, by_source) de tous les membres d'une équipe.
  function aggregateTeam(members: OverviewMember[]): { total: number; minutes: number; by_source: Record<string, number>; active: number } {
    return members.reduce((acc, m) => {
      acc.total   += m.total_activities;
      acc.minutes += m.total_minutes;
      acc.active  += m.active_days;
      for (const [k, v] of Object.entries(m.by_source)) acc.by_source[k] = (acc.by_source[k] ?? 0) + v;
      return acc;
    }, { total: 0, minutes: 0, by_source: {} as Record<string, number>, active: 0 });
  }

  const MODES: Array<{ key: Mode; label: string }> = [
    { key: "employee", label: "Par Employé" },
    { key: "team",     label: "Par Équipe"  },
    { key: "global",   label: "Vue Globale" },
  ];

  /* ── Computed insight for employee mode ── */
  const insight = cmpData ? trendInsight(cmpData.period2, cmpData.period1) : null;

  const util1 = cmpData && cmpData.period1.work_days > 0 ? Math.min(100, Math.round((cmpData.period1.active_days / cmpData.period1.work_days) * 100)) : 0;
  const util2 = cmpData && cmpData.period2.work_days > 0 ? Math.min(100, Math.round((cmpData.period2.active_days / cmpData.period2.work_days) * 100)) : 0;
  const eff1  = cmpData && cmpData.period1.active_days > 0 ? Math.round(cmpData.period1.total_activities / cmpData.period1.active_days) : 0;
  const eff2  = cmpData && cmpData.period2.active_days > 0 ? Math.round(cmpData.period2.total_activities / cmpData.period2.active_days) : 0;

  return (
    <div className="cmp-panel">

      {/* ── Header ── */}
      <div className="tp-header">
        <div>
          <h2 className="tp-header__title">Comparaison</h2>
          <p className="tp-header__sub">Analysez l'évolution des performances entre deux périodes</p>
        </div>
        <button className="refresh-btn" onClick={() => mode === "employee" ? loadEmployee() : loadOverviews()} disabled={loading}>
          {loading ? "…" : "⟳ Actualiser"}
        </button>
      </div>

      {/* ── Mode tabs ── */}
      <div className="cmp-mode-tabs">
        {MODES.map(m => (
          <button key={m.key} className={`cmp-mode-tab${mode === m.key ? " active" : ""}`} onClick={() => setMode(m.key)}>
            {m.label}
          </button>
        ))}
      </div>

      {/* ── Period pickers (shared) ── */}
      <div className="cmp-period-row">
        <div className="cmp-period-col">
          <div className="cmp-period-label cmp-period-label--p1">Période 1</div>
          <input type="month" className="cmp-month-input" value={month1} onChange={e => setMonth1(e.target.value)} />
        </div>
        {mode === "employee" && (
          <div className="cmp-period-col cmp-period-col--center">
            <div className="cmp-period-label">Employé</div>
            <select className="tp-filter-sel" value={member} onChange={e => setMember(e.target.value)}>
              {aiEmps.map(e => (
                <option key={e.username} value={e.username}>
                  {e.first} {e.last} ({e.team})
                </option>
              ))}
            </select>
          </div>
        )}
        <div className="cmp-period-col cmp-period-col--right">
          <div className="cmp-period-label cmp-period-label--p2">Période 2</div>
          <input type="month" className="cmp-month-input" value={month2} onChange={e => setMonth2(e.target.value)} />
        </div>
      </div>

      {error && <div className="error">{error}</div>}
      {loading && <div className="muted" style={{ textAlign: "center", padding: "3rem" }}>Chargement des données…</div>}

      {/* ══════════════════════════════════════════
          MODE: Employé
      ══════════════════════════════════════════ */}
      {!loading && mode === "employee" && cmpData && (
        <div className="cmp-content">
          {/* Period headers */}
          <div className="cmp-header-row">
            <div />
            <div className="cmp-col-head cmp-col-head--p1">{fmtMonth(cmpData.period1.month)}</div>
            <div className="cmp-col-head cmp-col-head--delta">Δ</div>
            <div className="cmp-col-head cmp-col-head--p2">{fmtMonth(cmpData.period2.month)}</div>
          </div>

          {/* AI insight */}
          {insight && (
            <div className="cmp-insight-box" style={{ borderLeftColor: insight.color }}>
              <span className="cmp-insight-icon"><IconAI size={16} /></span>
              <span>{insight.text}</span>
            </div>
          )}

          {/* Utilization rate bars */}
          <div className="cmp-util-section">
            <div className="cmp-util-label">Taux d'utilisation</div>
            <div className="cmp-util-bars">
              <div className="cmp-util-bar-wrap">
                <span className="cmp-util-pct" style={{ color: "#2563eb" }}>{util1}%</span>
                <div className="cmp-util-track"><div className="cmp-util-fill" style={{ width: `${util1}%`, background: "#2563eb" }} /></div>
              </div>
              <span className="cmp-delta" style={{ color: deltaColor(util2, util1) }}>{delta(util2, util1)}</span>
              <div className="cmp-util-bar-wrap">
                <div className="cmp-util-track"><div className="cmp-util-fill" style={{ width: `${util2}%`, background: "#7c3aed" }} /></div>
                <span className="cmp-util-pct" style={{ color: "#7c3aed" }}>{util2}%</span>
              </div>
            </div>
          </div>

          {/* Stats rows */}
          <StatRow label="Activités totales"   v1={cmpData.period1.total_activities}  v2={cmpData.period2.total_activities}  isNum />
          <StatRow label="Temps tracé"          v1={cmpData.period1.total_minutes}     v2={cmpData.period2.total_minutes} />
          <StatRow label="Jours actifs"         v1={cmpData.period1.active_days}       v2={cmpData.period2.active_days}       isNum />
          <StatRow label="Efficacité (act/jour)" v1={eff1}                              v2={eff2}                              isNum />

          <div className="cmp-src-section">
            <div className="cmp-src-title">Détail par source</div>
            {(["gitlab", "jira", "outlook"] as const).map(src => (
              <div key={src} className="cmp-src-row">
                <span className="cmp-src-dot" style={{ background: SRC_COLOR[src] }} />
                <StatRow
                  label={src.charAt(0).toUpperCase() + src.slice(1)}
                  v1={cmpData.period1.by_source[src] ?? 0}
                  v2={cmpData.period2.by_source[src] ?? 0}
                  isNum
                />
              </div>
            ))}
          </div>
        </div>
      )}

      {/* ══════════════════════════════════════════
          MODE: Par Équipe
      ══════════════════════════════════════════ */}
      {!loading && mode === "team" && ov1 && ov2 && (
        <div className="cmp-content">
          <div className="cmp-header-row">
            <div />
            <div className="cmp-col-head cmp-col-head--p1">{fmtMonth(month1)}</div>
            <div className="cmp-col-head cmp-col-head--delta">Δ</div>
            <div className="cmp-col-head cmp-col-head--p2">{fmtMonth(month2)}</div>
          </div>

          {aiEmps.length === 0 && (
            <div className="cmp-insight-box" style={{ borderLeftColor: "#d97706" }}>
              <span><IconWarning size={16} /></span>
              <span>Données d'équipes non disponibles. Assurez-vous que le fichier employees.csv est chargé.</span>
            </div>
          )}

          {(() => {
            const groups1 = groupByTeam(ov1.members);
            const groups2 = groupByTeam(ov2.members);
            const allTeams = Array.from(new Set([...groups1.keys(), ...groups2.keys()])).sort();

            return allTeams.map(team => {
              const m1 = groups1.get(team) ?? [];
              const m2 = groups2.get(team) ?? [];
              const a1 = aggregateTeam(m1);
              const a2 = aggregateTeam(m2);
              return (
                <div key={team} className="cmp-team-card card">
                  <div className="cmp-team-card__head">
                    <span className="cmp-team-name">{team}</span>
                    <span className="cmp-team-size">{m1.length || m2.length} membres</span>
                  </div>
                  <StatRow label="Activités totales" v1={a1.total}   v2={a2.total}   isNum />
                  <StatRow label="Temps tracé"       v1={a1.minutes} v2={a2.minutes} />
                  <StatRow label="Jours actifs (tot.)" v1={a1.active} v2={a2.active} isNum />
                  <div className="cmp-src-section" style={{ marginTop: "0.5rem" }}>
                    {(["gitlab", "jira", "outlook"] as const).map(src => (
                      <div key={src} className="cmp-src-row">
                        <span className="cmp-src-dot" style={{ background: SRC_COLOR[src] }} />
                        <StatRow
                          label={src.charAt(0).toUpperCase() + src.slice(1)}
                          v1={a1.by_source[src] ?? 0}
                          v2={a2.by_source[src] ?? 0}
                          isNum
                        />
                      </div>
                    ))}
                  </div>
                </div>
              );
            });
          })()}
        </div>
      )}

      {/* ══════════════════════════════════════════
          MODE: Vue Globale (leaderboard)
      ══════════════════════════════════════════ */}
      {!loading && mode === "global" && ov1 && ov2 && (
        <div className="cmp-content">
          <div className="cmp-global-header">
            <div className="cmp-global-period cmp-global-period--p1">{fmtMonth(month1)}</div>
            <div className="cmp-global-period cmp-global-period--p2">{fmtMonth(month2)}</div>
          </div>

          {(() => {
            const sc1 = normalize(ov1.members);
            const sc2 = normalize(ov2.members);
            const all = Array.from(new Map([...ov1.members, ...ov2.members].map(m => [m.resource_id, m])).values());

            const sorted1 = [...ov1.members].sort((a, b) => (sc1.get(b.resource_id) ?? 0) - (sc1.get(a.resource_id) ?? 0));
            const sorted2 = [...ov2.members].sort((a, b) => (sc2.get(b.resource_id) ?? 0) - (sc2.get(a.resource_id) ?? 0));

            const rank1 = new Map(sorted1.map((m, i) => [m.resource_id, i + 1]));
            const rank2 = new Map(sorted2.map((m, i) => [m.resource_id, i + 1]));

            return (
              <div className="cmp-global-table-wrap">
                <table className="ranking-table">
                  <thead>
                    <tr>
                      <th className="ranking-th ranking-th--rank">#</th>
                      <th className="ranking-th">Employé</th>
                      <th className="ranking-th ranking-th--right" style={{ color: "#2563eb" }}>Score {fmtMonth(month1).split(" ")[0]}</th>
                      <th className="ranking-th ranking-th--right" style={{ color: "#7c3aed" }}>Score {fmtMonth(month2).split(" ")[0]}</th>
                      <th className="ranking-th ranking-th--right">Évolution</th>
                      <th className="ranking-th ranking-th--right">Activités P1</th>
                      <th className="ranking-th ranking-th--right">Activités P2</th>
                      <th className="ranking-th" style={{ textAlign: "center" }}>Rang P2</th>
                    </tr>
                  </thead>
                  <tbody>
                    {sorted2.map((m2entry, i) => {
                      const id    = m2entry.resource_id;
                      const s2    = sc2.get(id) ?? 0;
                      const s1    = sc1.get(id) ?? 0;
                      const r2    = i + 1;
                      const r1    = rank1.get(id) ?? "-";
                      const m1e   = ov1.members.find(m => m.resource_id === id);
                      const trend = s2 > s1 + 5 ? "▲" : s2 < s1 - 5 ? "▼" : "—";
                      const tcolor = trend === "▲" ? "#059669" : trend === "▼" ? "#dc2626" : "#94a3b8";
                      const acColor = ALERT_COLOR[m2entry.alert.level] ?? "#94a3b8";
                      return (
                        <tr key={id} className={`ranking-row${r2 <= 3 ? " ranking-row--top" : ""}`}>
                          <td className="ranking-td ranking-td--rank">
                            {r2 <= 3 ? <span className="rank-badge"><IconMedal rank={r2 as 1 | 2 | 3} size={20} /></span> : <span className="rank-num">{r2}</span>}
                          </td>
                          <td className="ranking-td">
                            <div className="ranking-member">
                              <div className="ranking-avatar" style={{ background: `hsl(${(id * 47) % 360}, 55%, 55%)` }}>
                                {(m2entry.full_name ?? m2entry.label)[0]?.toUpperCase()}
                              </div>
                              <div>
                                <div className="ranking-name">{m2entry.full_name ?? m2entry.label}</div>
                                {m2entry.team && <div style={{ fontSize: "0.72rem", color: "#94a3b8" }}>{m2entry.team}</div>}
                              </div>
                            </div>
                          </td>
                          <td className="ranking-td ranking-td--right">
                            <div className="score-cell">
                              <span className="score-val" style={{ color: "#2563eb" }}>{s1}</span>
                              <div className="score-bar-track">
                                <div className="score-bar-fill" style={{ width: `${s1}%`, background: "#2563eb44" }} />
                              </div>
                            </div>
                          </td>
                          <td className="ranking-td ranking-td--right">
                            <div className="score-cell">
                              <span className="score-val" style={{ color: "#7c3aed" }}>{s2}</span>
                              <div className="score-bar-track">
                                <div className="score-bar-fill" style={{ width: `${s2}%`, background: "#7c3aed44" }} />
                              </div>
                            </div>
                          </td>
                          <td className="ranking-td ranking-td--right">
                            <span style={{ color: tcolor, fontWeight: 700 }}>{trend}</span>
                            <span className="muted" style={{ fontSize: "0.75rem", marginLeft: 4 }}>
                              {s2 !== s1 ? (s2 > s1 ? `+${s2 - s1}` : s2 - s1) : "="}
                            </span>
                          </td>
                          <td className="ranking-td ranking-td--right muted">{m1e?.total_activities ?? "–"}</td>
                          <td className="ranking-td ranking-td--right">{m2entry.total_activities}</td>
                          <td className="ranking-td" style={{ textAlign: "center" }}>
                            <span className="status-badge" style={{ background: acColor + "18", color: acColor, border: `1px solid ${acColor}33` }}>
                              {m2entry.alert.label}
                            </span>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            );
          })()}
        </div>
      )}
    </div>
  );
};
