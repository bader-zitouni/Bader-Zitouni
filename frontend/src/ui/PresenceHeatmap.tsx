import React from "react";
import { IconCalendarGrid } from "./Icons";

const API_BASE = (import.meta as any).env?.VITE_API_BASE_URL ?? "http://127.0.0.1:8000";

type HeatmapData = { year: number; team: string | null; days: Record<string, number>; teams: string[] };

const MONTHS_FR = ["Jan","Fév","Mar","Avr","Mai","Jun","Jul","Aoû","Sep","Oct","Nov","Déc"];
const DAYS_FR   = ["L","M","M","J","V","S","D"];

// Détermine la couleur d'une cellule de la heatmap selon l'intensité
// d'activité (count) relative au maximum observé (max), style GitHub.
function getColor(count: number, max: number): string {
  if (count === 0) return "#f1f5f9";
  const pct = count / max;
  if (pct < 0.2) return "#fde8ec";
  if (pct < 0.4) return "#fbb6c3";
  if (pct < 0.6) return "#f4607a";
  if (pct < 0.8) return "#E31837";
  return "#9b0f24";
}

/**
 * Heatmap annuelle d'activité (style contributions GitHub), filtrable par
 * année et équipe. Récupère les données via GET /hr/heatmap du backend.
 * Utilisé dans DashboardLayout.tsx (onglet RH). Note : la prop `token`
 * est déclarée mais non utilisée par le composant.
 */
export const PresenceHeatmap: React.FC<{ token: string }> = () => {
  const [year, setYear]     = React.useState(2025);
  const [team, setTeam]     = React.useState<string>("all");
  const [data, setData]     = React.useState<HeatmapData | null>(null);
  const [loading, setLoading] = React.useState(false);
  const [tooltip, setTooltip] = React.useState<{ x: number; y: number; date: string; count: number } | null>(null);

  React.useEffect(() => {
    setLoading(true);
    const q = team === "all" ? `year=${year}` : `year=${year}&team=${team}`;
    fetch(`${API_BASE}/hr/heatmap?${q}`)
      .then(r => r.json()).then(setData).catch(() => setData(null)).finally(() => setLoading(false));
  }, [year, team]);

  const days = data?.days ?? {};
  const max  = Math.max(...Object.values(days), 1);

  // Build weeks grid for the year
  const jan1 = new Date(year, 0, 1);
  const startDow = (jan1.getDay() + 6) % 7; // Mon=0
  const totalDays = (year % 4 === 0 && (year % 100 !== 0 || year % 400 === 0)) ? 366 : 365;

  // Cells: null for padding, date string for real days
  const cells: (string | null)[] = Array(startDow).fill(null);
  for (let i = 0; i < totalDays; i++) {
    const d = new Date(year, 0, i + 1);
    cells.push(`${year}-${String(d.getMonth()+1).padStart(2,"0")}-${String(d.getDate()).padStart(2,"0")}`);
  }
  while (cells.length % 7 !== 0) cells.push(null);

  const weeks: (string | null)[][] = [];
  for (let i = 0; i < cells.length; i += 7) weeks.push(cells.slice(i, i + 7));

  // Month label positions (which week does each month start?)
  const monthWeeks: { label: string; week: number }[] = [];
  for (let m = 0; m < 12; m++) {
    const firstDay = new Date(year, m, 1);
    const dayOfYear = Math.floor((firstDay.getTime() - jan1.getTime()) / 86400000);
    const weekIdx   = Math.floor((dayOfYear + startDow) / 7);
    if (weekIdx < weeks.length) monthWeeks.push({ label: MONTHS_FR[m], week: weekIdx });
  }

  // Stats
  const activeDays = Object.keys(days).length;
  const totalAct   = Object.values(days).reduce((s, v) => s + v, 0);
  const peakDay    = Object.entries(days).sort((a, b) => b[1] - a[1])[0];

  return (
    <div className="hm-page">
      <div className="hm-header">
        <div className="hm-header__left">
          <div className="hm-header__icon"><IconCalendarGrid size={22} /></div>
          <div>
            <div className="hm-header__title">Heatmap de présence</div>
            <div className="hm-header__sub">Activité quotidienne style GitHub · filtrable par équipe</div>
          </div>
        </div>
        <div className="hm-header__controls">
          <select className="v-select" value={year} onChange={e => setYear(Number(e.target.value))}>
            {[2025, 2024, 2023].map(y => <option key={y} value={y}>{y}</option>)}
          </select>
          <select className="v-select" value={team} onChange={e => setTeam(e.target.value)}>
            <option value="all">Toutes les équipes</option>
            {data?.teams.map(t => <option key={t} value={t}>{t}</option>)}
          </select>
        </div>
      </div>

      {/* KPI strip */}
      <div className="hm-kpis">
        <div className="hm-kpi"><span className="hm-kpi__val">{activeDays}</span><span className="hm-kpi__lbl">Jours actifs</span></div>
        <div className="hm-kpi"><span className="hm-kpi__val" style={{ color: "#E31837" }}>{totalAct.toLocaleString()}</span><span className="hm-kpi__lbl">Activités totales</span></div>
        <div className="hm-kpi">
          <span className="hm-kpi__val">{totalAct > 0 ? Math.round(totalAct / activeDays) : 0}</span>
          <span className="hm-kpi__lbl">Moy/jour actif</span>
        </div>
        <div className="hm-kpi">
          <span className="hm-kpi__val" style={{ color: "#E31837" }}>{max}</span>
          <span className="hm-kpi__lbl">Pic d'activité</span>
        </div>
        {peakDay && (
          <div className="hm-kpi">
            <span className="hm-kpi__val" style={{ fontSize: "0.85rem" }}>{peakDay[0]}</span>
            <span className="hm-kpi__lbl">Jour le + actif</span>
          </div>
        )}
      </div>

      {loading && <div className="td-loading"><div className="ai-skeleton"><span/><span/><span/></div></div>}

      {/* Heatmap grid */}
      {!loading && data && (
        <div className="hm-card">
          <div className="hm-grid-wrap" onMouseLeave={() => setTooltip(null)}>
            {/* Day-of-week labels */}
            <div className="hm-dow-labels">
              {DAYS_FR.map((d, i) => <div key={i} className="hm-dow">{i % 2 === 0 ? d : ""}</div>)}
            </div>

            <div className="hm-grid-area">
              {/* Month labels */}
              <div className="hm-month-labels">
                {monthWeeks.map(({ label, week }) => (
                  <div key={label} className="hm-month-label" style={{ gridColumnStart: week + 1 }}>{label}</div>
                ))}
              </div>

              {/* Weeks */}
              <div className="hm-grid">
                {weeks.map((week, wi) => (
                  <div key={wi} className="hm-week">
                    {week.map((dateStr, di) => {
                      if (!dateStr) return <div key={di} className="hm-cell hm-cell--empty" />;
                      const count = days[dateStr] ?? 0;
                      const bg    = getColor(count, max);
                      const isWeekend = di >= 5;
                      return (
                        <div
                          key={di}
                          className={`hm-cell${isWeekend ? " hm-cell--weekend" : ""}`}
                          style={{ background: bg, opacity: isWeekend && count === 0 ? 0.4 : 1 }}
                          onMouseEnter={e => {
                            const rect = (e.target as HTMLElement).getBoundingClientRect();
                            setTooltip({ x: rect.left, y: rect.top - 48, date: dateStr, count });
                          }}
                        />
                      );
                    })}
                  </div>
                ))}
              </div>
            </div>
          </div>

          {/* Legend */}
          <div className="hm-legend">
            <span className="hm-legend__label">Moins</span>
            {[0, 0.1, 0.3, 0.55, 0.8, 1].map(pct => (
              <div key={pct} className="hm-legend__cell" style={{ background: getColor(pct * max, max) }} />
            ))}
            <span className="hm-legend__label">Plus</span>
          </div>
        </div>
      )}

      {/* Tooltip */}
      {tooltip && (
        <div className="hm-tooltip" style={{ left: tooltip.x, top: tooltip.y }}>
          <strong>{tooltip.date}</strong>
          <span>{tooltip.count > 0 ? `${tooltip.count} activités` : "Aucune activité"}</span>
        </div>
      )}
    </div>
  );
};
