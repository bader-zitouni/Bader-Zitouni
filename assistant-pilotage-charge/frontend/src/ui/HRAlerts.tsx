import React from "react";
import { IconAlert, IconCheck, IconIdea, IconClock, IconFire, IconTrend, IconChart, IconArrowUp, IconArrowDown } from "./Icons";

const API_BASE = (import.meta as any).env?.VITE_API_BASE_URL ?? "http://127.0.0.1:8000";

type Alert = {
  id: string; severity: "critical" | "high" | "medium" | "low";
  type: string; icon: string; title: string; description: string;
  employee: string; team: string; username: string; score: number; metric: number;
  action: string;
};
type AlertsData = { month: string; alerts: Alert[]; counts: Record<string, number> };

const MONTHS = [
  "2025-12","2025-11","2025-10","2025-09","2025-08","2025-07","2025-06","2025-05","2025-04",
  "2024-12","2024-11","2024-10","2024-09","2024-08","2024-07","2024-06","2024-05","2024-04",
  "2023-12","2023-10","2023-07","2023-04",
  "2022-12","2022-10","2022-07","2022-04",
];
// Formate une clé mois "YYYY-MM" en libellé français lisible (ex: "octobre 2025").
function fmtMonth(m: string) {
  return new Date(m + "-15").toLocaleString("fr-FR", { month: "long", year: "numeric" });
}

const SEV_STYLE: Record<string, { bg: string; border: string; text: string; badge: string }> = {
  critical: { bg: "#fef2f2", border: "#fca5a5", text: "#dc2626", badge: "#dc2626" },
  high:     { bg: "#fff7ed", border: "#fdba74", text: "#ea580c", badge: "#ea580c" },
  medium:   { bg: "#fefce8", border: "#fde047", text: "#ca8a04", badge: "#ca8a04" },
  low:      { bg: "#f8fafc", border: "#cbd5e1", text: "#64748b", badge: "#64748b" },
};
const SEV_LABEL: Record<string, string> = {
  critical: "Critique", high: "Élevé", medium: "Modéré", low: "Faible",
};
const TYPE_LABEL: Record<string, string> = {
  surcharge_reunions: "Surcharge réunions",
  inactivite_dev: "Inactivité dev",
  reunionite: "Réunionite",
  chute_dev: "Baisse d'activité dev",
  desequilibre: "Déséquilibre",
};
const TYPE_ICON: Record<string, React.FC<{ size?: number }>> = {
  surcharge_reunions: IconClock,
  inactivite_dev: IconTrend,
  reunionite: IconChart,
  chute_dev: IconTrend,
  desequilibre: IconFire,
};

// Rend une description d'alerte en transformant le markdown **gras** en <strong>.
function renderDesc(text: string) {
  const parts = text.split(/\*\*(.+?)\*\*/g);
  return parts.map((p, i) => i % 2 === 1 ? <strong key={i}>{p}</strong> : p);
}

/**
 * Tableau de bord des alertes RH (surcharge, inactivité, burnout, etc.)
 * générées automatiquement côté backend. Récupère les données via
 * GET /hr/alerts du backend, filtrables par mois/période, sévérité et type.
 * Utilisé dans DashboardLayout.tsx (onglet RH).
 */
export const HRAlerts: React.FC<{ token: string }> = () => {
  const [month, setMonth]     = React.useState("2024-10");
  const [period, setPeriod]   = React.useState<"month" | "all">("month");
  const [data, setData]       = React.useState<AlertsData | null>(null);
  const [loading, setLoading] = React.useState(false);
  const [sevFilter, setSevFilter] = React.useState("all");
  const [typeFilter, setTypeFilter] = React.useState("all");
  const [expanded, setExpanded]    = React.useState<string | null>(null);

  React.useEffect(() => {
    setLoading(true);
    const q = period === "all" ? `month=${month}&period=all` : `month=${month}`;
    fetch(`${API_BASE}/hr/alerts?${q}`)
      .then(r => r.json()).then(setData).catch(() => setData(null)).finally(() => setLoading(false));
  }, [month, period]);

  const filtered = (data?.alerts ?? []).filter(a =>
    (sevFilter === "all" || a.severity === sevFilter) &&
    (typeFilter === "all" || a.type === typeFilter)
  );

  return (
    <div className="alerts-page">
      {/* Header */}
      <div className="alerts-header">
        <div className="alerts-header__left">
          <div className="alerts-header__icon"><IconAlert size={22} /></div>
          <div>
            <div className="alerts-header__title">Alertes RH</div>
            <div className="alerts-header__sub">Détection automatique · triées par sévérité · actions recommandées</div>
          </div>
        </div>
        <div style={{ display: "flex", gap: "0.5rem", alignItems: "center" }}>
          <div style={{ display: "flex", borderRadius: "8px", overflow: "hidden", border: "1px solid #e2e8f0" }}>
            <button
              style={{ padding: "0.4rem 0.8rem", fontSize: "0.8rem", fontWeight: period === "month" ? 700 : 400,
                background: period === "month" ? "#E31837" : "#fff", color: period === "month" ? "#fff" : "#64748b",
                border: "none", cursor: "pointer" }}
              onClick={() => setPeriod("month")}
            >Par mois</button>
            <button
              style={{ padding: "0.4rem 0.8rem", fontSize: "0.8rem", fontWeight: period === "all" ? 700 : 400,
                background: period === "all" ? "#E31837" : "#fff", color: period === "all" ? "#fff" : "#64748b",
                border: "none", cursor: "pointer" }}
              onClick={() => setPeriod("all")}
            >Toute la durée</button>
          </div>
          {period === "month" && (
            <select className="v-select" value={month} onChange={e => setMonth(e.target.value)}>
              {MONTHS.map(m => <option key={m} value={m}>{fmtMonth(m)}</option>)}
            </select>
          )}
        </div>
      </div>

      {/* Severity counters */}
      {data && (
        <div className="alerts-counts">
          {(["critical","high","medium"] as const).map(sev => {
            const s = SEV_STYLE[sev];
            const count = data.counts[sev] ?? 0;
            return (
              <button
                key={sev}
                className={`alerts-count-card${sevFilter === sev ? " alerts-count-card--active" : ""}`}
                style={{ background: s.bg, borderColor: sevFilter === sev ? s.badge : s.border }}
                onClick={() => setSevFilter(sevFilter === sev ? "all" : sev)}
              >
                <span className="alerts-count-card__num" style={{ color: s.text }}>{count}</span>
                <span className="alerts-count-card__lbl" style={{ color: s.text }}>{SEV_LABEL[sev]}</span>
              </button>
            );
          })}
          <div className="alerts-count-card" style={{ background: "#f0fdf4", borderColor: "#86efac" }}>
            <span className="alerts-count-card__num" style={{ color: "#16a34a" }}>{data.counts.total ?? 0}</span>
            <span className="alerts-count-card__lbl" style={{ color: "#16a34a" }}>Total alertes</span>
          </div>
        </div>
      )}

      {/* Type filter chips */}
      <div className="alerts-type-filters">
        <span className="alerts-type-label">Filtrer :</span>
        {["all","surcharge_reunions","inactivite_dev","reunionite","chute_dev","desequilibre"].map(t => (
          <button
            key={t}
            className={`emp-sort-chip${typeFilter === t ? " emp-sort-chip--active" : ""}`}
            onClick={() => setTypeFilter(t)}
          >
            {t === "all" ? "Tous types" : TYPE_LABEL[t] ?? t}
          </button>
        ))}
        <span style={{ marginLeft: "auto", fontSize: "0.78rem", color: "#94a3b8" }}>
          {filtered.length} alerte{filtered.length !== 1 ? "s" : ""}
        </span>
      </div>

      {loading && <div className="td-loading"><div className="ai-skeleton"><span/><span/><span/></div></div>}

      {/* Alerts list */}
      {!loading && filtered.length === 0 && (
        <div className="emp-empty">
          <div className="emp-empty__icon"><IconCheck size={40} /></div>
          <div className="emp-empty__text">
            {data ? "Aucune alerte pour ces critères — situation saine !" : "Chargement…"}
          </div>
        </div>
      )}

      <div className="alerts-list">
        {filtered.map(alert => {
          const s   = SEV_STYLE[alert.severity];
          const isExp = expanded === alert.id;
          return (
            <div
              key={alert.id}
              className={`alert-card${isExp ? " alert-card--expanded" : ""}`}
              style={{ borderColor: isExp ? s.badge : s.border, background: isExp ? s.bg : "#fff" }}
            >
              <div className="alert-card__main" onClick={() => setExpanded(isExp ? null : alert.id)}>
                {/* Left: icon + severity */}
                <div className="alert-card__left">
                  <span className="alert-card__icon" style={{ color: s.text }}>
                    {React.createElement(TYPE_ICON[alert.type] ?? IconAlert, { size: 18 })}
                  </span>
                  <span className="alert-card__sev-badge" style={{ background: s.badge }}>{SEV_LABEL[alert.severity]}</span>
                </div>

                {/* Center: info */}
                <div className="alert-card__center">
                  <div className="alert-card__title">{alert.title}</div>
                  <div className="alert-card__desc">{renderDesc(alert.description)}</div>
                  <div className="alert-card__meta">
                    <span className="alert-card__team">{alert.team}</span>
                    <span className="alert-card__type">{TYPE_LABEL[alert.type] ?? alert.type}</span>
                    <span className="alert-card__score">Score: {alert.score}/100</span>
                  </div>
                </div>

                {/* Right: metric + expand */}
                <div className="alert-card__right">
                  <div className="alert-card__metric" style={{ color: s.text }}>
                    {alert.type === "surcharge_reunions"
                      ? `${alert.metric} min/j`
                      : alert.type === "inactivite_dev"
                      ? `${alert.metric} réunions`
                      : alert.type === "reunionite"
                      ? `${alert.metric} meetings`
                      : alert.type === "chute_dev"
                      ? `-${alert.metric} contrib.`
                      : alert.type === "desequilibre"
                      ? `${alert.metric} réunions`
                      : `${alert.metric}`}
                  </div>
                  <span className="alert-card__expand">{isExp ? <IconArrowUp size={12} /> : <IconArrowDown size={12} />}</span>
                </div>
              </div>

              {/* Expanded: action recommended */}
              {isExp && (
                <div className="alert-card__action">
                  <span className="alert-card__action-label"><IconIdea size={13} /> Action recommandée</span>
                  <p className="alert-card__action-text">{alert.action}</p>
                </div>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
};
