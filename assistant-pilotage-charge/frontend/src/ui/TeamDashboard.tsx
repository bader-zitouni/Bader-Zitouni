import React from "react";
import {
  IconTeam, IconUser, IconIdea, IconCalendarGrid, IconTrophy, IconStar,
  IconArrowUp, IconArrowDown, IconBuilding, StatusDot,
} from "./Icons";

const API_BASE = (import.meta as any).env?.VITE_API_BASE_URL ?? "http://127.0.0.1:8000";

type TopPerformer = { username: string; full_name: string; score: number };
type Lead = { username: string; full_name: string };
type TeamRow = {
  team: string; member_count: number;
  avg_score: number; prev_avg_score: number; score_delta: number; trend: "up" | "down" | "stable";
  avg_min_per_day: number; overloaded_count: number; high_load_count: number;
  total_activities: number; prev_total_activities: number; activity_delta: number;
  top_performer: TopPerformer; leads: Lead[]; work_days: number;
};
type DashData = { month: string; prev_month: string; teams: TeamRow[] };

const MONTHS = [
  "2025-12","2025-11","2025-10","2025-09","2025-08","2025-07","2025-06","2025-05","2025-04",
  "2024-12","2024-11","2024-10","2024-09","2024-08","2024-07","2024-06","2024-05","2024-04",
  "2023-12","2023-10","2023-07","2023-04",
  "2022-12","2022-10","2022-07","2022-04",
];
// Formate une clé "AAAA-MM" en libellé mois/année français (ex. "octobre 2024")
function fmtMonth(m: string) {
  return new Date(m + "-15").toLocaleString("fr-FR", { month: "long", year: "numeric" });
}
// Formate une durée en minutes en texte "XhYm" compact
function fmtMin(min: number) {
  const h = Math.floor(min / 60), r = min % 60;
  return h > 0 ? `${h}h${r > 0 ? r + "m" : ""}` : `${r}m`;
}

const TEAM_COLORS: Record<string, string> = {
  backend: "#6B4FBB", frontend: "#0078D4", qa: "#059669",
  devops: "#E31837", "data-engineering": "#FA7343", mobile: "#ca8a04",
  security: "#dc2626", data: "#7c3aed",
};

// Sous-composant : pastille visuelle indiquant la tendance du score d'équipe (hausse/baisse/stable)
const TrendBadge: React.FC<{ trend: string; delta: number }> = ({ trend, delta }) => {
  if (trend === "up")     return <span className="td-trend td-trend--up">↑ +{delta} pts</span>;
  if (trend === "down")   return <span className="td-trend td-trend--down">↓ {delta} pts</span>;
  return <span className="td-trend td-trend--stable">→ stable</span>;
};

// Sous-composant : anneau de progression SVG affichant un score /100 avec code couleur (vert/orange/rouge)
const ScoreRing: React.FC<{ score: number; size?: number }> = ({ score, size = 64 }) => {
  const R = size / 2 - 6, cx = size / 2, cy = size / 2;
  const circ = 2 * Math.PI * R;
  const color = score >= 70 ? "#16a34a" : score >= 45 ? "#ea580c" : "#dc2626";
  return (
    <svg width={size} height={size} viewBox={`0 0 ${size} ${size}`}>
      <circle cx={cx} cy={cy} r={R} fill="none" stroke="#f1f5f9" strokeWidth="6" />
      <circle cx={cx} cy={cy} r={R} fill="none" stroke={color} strokeWidth="6"
        strokeLinecap="round" strokeDasharray={`${(score / 100) * circ} ${circ}`}
        transform={`rotate(-90 ${cx} ${cy})`} />
      <text x={cx} y={cy + 1} textAnchor="middle" dominantBaseline="middle"
        fontSize={size < 50 ? "11" : "14"} fontWeight="800" fill="#0D1117">{score}</text>
    </svg>
  );
};

/**
 * Dashboard agrégé par équipe (RH) : score moyen, tendance vs mois précédent, surcharge, top performer.
 * Charge les données depuis /hr/team-dashboard (backend/app/routers, module RH) pour le mois sélectionné.
 * Note : le prop "token" est déclaré mais n'est pas utilisé (l'appel fetch ne l'envoie pas).
 */
export const TeamDashboard: React.FC<{ token: string }> = () => {
  const [month, setMonth] = React.useState("2024-10");
  const [data, setData] = React.useState<DashData | null>(null);
  const [loading, setLoading] = React.useState(false);
  const [expanded, setExpanded] = React.useState<string | null>(null);

  // Recharge les données du dashboard équipe à chaque changement de mois sélectionné
  React.useEffect(() => {
    setLoading(true);
    fetch(`${API_BASE}/hr/team-dashboard?month=${month}`)
      .then(r => r.json()).then(setData).catch(() => setData(null)).finally(() => setLoading(false));
  }, [month]);

  // Agrège les totaux globaux (effectifs, surcharge, score moyen) à partir des données par équipe
  const totals = data ? {
    members: data.teams.reduce((s, t) => s + t.member_count, 0),
    overloaded: data.teams.reduce((s, t) => s + t.overloaded_count, 0),
    high: data.teams.reduce((s, t) => s + t.high_load_count, 0),
    avgScore: data.teams.length ? Math.round(data.teams.reduce((s, t) => s + t.avg_score, 0) / data.teams.length) : 0,
  } : null;

  return (
    <div className="td-page">
      {/* Header */}
      <div className="td-header">
        <div className="td-header__left">
          <div className="td-header__icon"><IconTeam size={22} /></div>
          <div>
            <div className="td-header__title">Dashboard Équipes</div>
            <div className="td-header__sub">Vue agrégée par équipe · comparaison mois précédent · tendances</div>
          </div>
        </div>
        <select className="v-select" value={month} onChange={e => setMonth(e.target.value)}>
          {MONTHS.map(m => <option key={m} value={m}>{fmtMonth(m)}</option>)}
        </select>
      </div>

      {loading && <div className="td-loading"><div className="ai-skeleton"><span/><span/><span/></div></div>}

      {data && totals && (
        <>
          {/* Global KPIs */}
          <div className="td-global-kpis">
            {[
              { Icon: IconUser, val: totals.members, lbl: "Employés actifs", color: "#0D1117" },
              { Icon: IconBuilding, val: data.teams.length, lbl: "Équipes", color: "#6B4FBB" },
              { Icon: () => <StatusDot color="#dc2626" size={12} />, val: totals.overloaded, lbl: "Surchargés", color: "#dc2626" },
              { Icon: () => <StatusDot color="#ea580c" size={12} />, val: totals.high, lbl: "Charge haute", color: "#ea580c" },
              { Icon: IconIdea, val: `${totals.avgScore}/100`, lbl: "Score moyen global", color: "#E31837" },
            ].map(k => (
              <div key={k.lbl} className="td-gkpi">
                <span className="td-gkpi__icon"><k.Icon size={18} /></span>
                <span className="td-gkpi__val" style={{ color: k.color }}>{k.val}</span>
                <span className="td-gkpi__lbl">{k.lbl}</span>
              </div>
            ))}
          </div>

          {/* Period label */}
          <div className="td-period-bar">
            <span className="td-period-cur"><IconCalendarGrid size={13} /> {fmtMonth(data.month)}</span>
            <span className="td-period-sep">vs</span>
            <span className="td-period-prev"><IconCalendarGrid size={13} /> {fmtMonth(data.prev_month)}</span>
          </div>

          {/* Team cards */}
          <div className="td-grid">
            {data.teams.map(team => {
              const color = TEAM_COLORS[team.team] ?? "#64748b";
              const isExp = expanded === team.team;
              return (
                <div key={team.team} className={`td-card${isExp ? " td-card--expanded" : ""}`}
                  style={{ "--team-color": color } as any}>
                  <div className="td-card__header" onClick={() => setExpanded(isExp ? null : team.team)}>
                    <div className="td-card__team-dot" style={{ background: color }} />
                    <div className="td-card__team-name">{team.team}</div>
                    <div className="td-card__member-count">{team.member_count} membres</div>
                    <TrendBadge trend={team.trend} delta={team.score_delta} />
                    <ScoreRing score={team.avg_score} size={52} />
                    <span className="td-card__expand">{isExp ? <IconArrowUp size={12} /> : <IconArrowDown size={12} />}</span>
                  </div>

                  <div className="td-card__body">
                    {/* Mini KPIs */}
                    <div className="td-card__kpis">
                      <div className="td-ckpi">
                        <span className="td-ckpi__val">{fmtMin(team.avg_min_per_day)}</span>
                        <span className="td-ckpi__lbl">Charge moy/jour</span>
                      </div>
                      <div className="td-ckpi">
                        <span className="td-ckpi__val" style={{ color: team.overloaded_count > 0 ? "#dc2626" : "#16a34a" }}>
                          {team.overloaded_count}
                        </span>
                        <span className="td-ckpi__lbl"><StatusDot color="#dc2626" size={8} /> Surchargés</span>
                      </div>
                      <div className="td-ckpi">
                        <span className="td-ckpi__val" style={{ color: team.high_load_count > 0 ? "#ea580c" : "#16a34a" }}>
                          {team.high_load_count}
                        </span>
                        <span className="td-ckpi__lbl"><StatusDot color="#ea580c" size={8} /> Charge haute</span>
                      </div>
                      <div className="td-ckpi">
                        <span className="td-ckpi__val">
                          {team.total_activities}
                          <span style={{ fontSize: "0.65rem", color: team.activity_delta >= 0 ? "#16a34a" : "#dc2626", marginLeft: 3 }}>
                            {team.activity_delta >= 0 ? `+${team.activity_delta}` : team.activity_delta}
                          </span>
                        </span>
                        <span className="td-ckpi__lbl">Activités totales</span>
                      </div>
                    </div>

                    {/* Top performer */}
                    <div className="td-card__top-perf">
                      <span className="td-card__top-label"><IconTrophy size={13} /> Top performer</span>
                      <div className="td-card__top-info">
                        <div className="td-card__top-avatar">{team.top_performer.full_name.charAt(0)}</div>
                        <span className="td-card__top-name">{team.top_performer.full_name}</span>
                        <span className="td-card__top-score">{team.top_performer.score}/100</span>
                        <ScoreRing score={team.top_performer.score} size={36} />
                      </div>
                    </div>

                    {/* Leads */}
                    {team.leads.length > 0 && (
                      <div className="td-card__leads">
                        <span className="td-card__leads-label"><IconStar size={11} /> Leads :</span>
                        {team.leads.map(l => (
                          <span key={l.username} className="td-card__lead-pill">{l.full_name}</span>
                        ))}
                      </div>
                    )}

                    {/* Score comparison bar */}
                    <div className="td-card__compare">
                      <div className="td-compare-row">
                        <span className="td-compare-lbl">Ce mois</span>
                        <div className="td-compare-bar">
                          <div style={{ width: `${team.avg_score}%`, background: color, height: "100%", borderRadius: "99px" }} />
                        </div>
                        <span className="td-compare-val">{team.avg_score}</span>
                      </div>
                      <div className="td-compare-row">
                        <span className="td-compare-lbl">Mois préc.</span>
                        <div className="td-compare-bar">
                          <div style={{ width: `${team.prev_avg_score}%`, background: "#cbd5e1", height: "100%", borderRadius: "99px" }} />
                        </div>
                        <span className="td-compare-val" style={{ color: "#94a3b8" }}>{team.prev_avg_score}</span>
                      </div>
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        </>
      )}
    </div>
  );
};
