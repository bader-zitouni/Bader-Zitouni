import React from "react";
import { AuthUser } from "../pages/LoginPage";
import { TaskAssignPanel } from "./TaskAssignPanel";
import { TeamOverview } from "./TeamOverview";
import { ComparisonPanel } from "./ComparisonPanel";
import { EmployeeSearch } from "./EmployeeSearch";
import { HRChat } from "./HRChat";
import { TeamDashboard } from "./TeamDashboard";
import { PresenceHeatmap } from "./PresenceHeatmap";
import { HRAlerts } from "./HRAlerts";
import { SyncStatusBadge } from "./SyncStatusBadge";
import {
  IconDashboard, IconTeam, IconCalendarGrid, IconAlert, IconSearch, IconCheck,
  IconList, IconTrend, IconBack, IconArrowRight, IconMeeting, IconClock,
  IconCommit, IconTask, IconFire, IconChart, IconAI, IconClose, StatusDot,
  IconDiamond, IconHex, IconMail,
} from "./Icons";

const API_BASE = (import.meta as any).env?.VITE_API_BASE_URL ?? "http://127.0.0.1:8000";

// ── Types ─────────────────────────────────────────────────────────────────────

type CalEvent = {
  id: number; title: string; activity_type: string;
  source: "jira" | "gitlab" | "outlook"; color: string;
  start: string; end: string; duration_minutes: number; project: string | null;
};
type CalData = {
  member: string; month: string; events: CalEvent[];
  by_day: Record<string, CalEvent[]>;
  summary: { total: number; by_source: Record<string, number> };
};
type Member = { id: string; label: string; username: string; team: string };
type WorkloadResult = {
  employee: string; date: string; label: string; confidence: number; color: string;
  probabilities: Record<string, number>; indicators: Record<string, number>;
};
type DayComment = { id: number; text: string; manager_email: string; created_at: string };
type TimelineEntry = {
  kind: "activity" | "idle" | "predicted"; time: string; end_time?: string;
  duration_minutes: number; source: string | null; badge: string;
  title: string; description: string; issue_key?: string | null; project_key?: string | null;
};
type DayTimeline = {
  date: string; weekday_label?: string;
  summary: { activity_count: number; tracked_minutes: number; display: string; first_trace_time?: string; last_trace_time?: string };
  timeline: TimelineEntry[];
};

// ── Constants ─────────────────────────────────────────────────────────────────

const SRC_LABEL: Record<string, string> = { jira: "Jira", gitlab: "GitLab", outlook: "Outlook" };
const SRC_COLOR: Record<string, string> = { jira: "#FA7343", gitlab: "#6B4FBB", outlook: "#0078D4" };
const WL_COLORS: Record<string, { bg: string; border: string; text: string }> = {
  Overloaded: { bg: "#fef2f2", border: "#fca5a5", text: "#dc2626" },
  High:       { bg: "#fff7ed", border: "#fdba74", text: "#ea580c" },
  Normal:     { bg: "#f0fdf4", border: "#86efac", text: "#16a34a" },
  Low:        { bg: "#f8fafc", border: "#cbd5e1", text: "#64748b" },
};
const WL_FR: Record<string, string> = { Overloaded: "Surcharge", High: "Charge haute", Normal: "Normal", Low: "Faible" };
const WEEKDAYS = ["Lun", "Mar", "Mer", "Jeu", "Ven", "Sam", "Dim"];

// ── Helpers ───────────────────────────────────────────────────────────────────

// Formate une date ISO en heure locale HH:mm (24h).
function fmtTime(iso: string) {
  return new Date(iso).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", hour12: false });
}
// Convertit une clé "YYYY-MM" en libellé mois/année lisible en français.
function fmtMonthLabel(yyyyMm: string) {
  return new Date(yyyyMm + "-15").toLocaleString("fr-FR", { month: "long", year: "numeric" });
}
// Décale une clé "YYYY-MM" de `delta` mois (utilisé par la navigation mois précédent/suivant).
function shiftMonth(yyyyMm: string, delta: number) {
  const [y, m] = yyyyMm.split("-").map(Number);
  const d = new Date(y, m - 1 + delta, 1);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`;
}

// ── SVG Bar Chart (daily activity) ────────────────────────────────────────────

/**
 * Histogramme SVG des activités par jour du mois (empilées par source Jira/GitLab/Outlook).
 * Cliquer sur une barre sélectionne le jour (remonte via onSelect) pour alimenter DayPanel/WorkloadPanel.
 */
const BarChart: React.FC<{ byDay: Record<string, CalEvent[]>; month: string; onSelect: (d: string) => void; selected: string | null }> = ({ byDay, month, onSelect, selected }) => {
  const [y, mo] = month.split("-").map(Number);
  const daysInMonth = new Date(y, mo, 0).getDate();
  const days = Array.from({ length: daysInMonth }, (_, i) => {
    const d = String(i + 1).padStart(2, "0");
    const key = `${month}-${d}`;
    const evts = byDay[key] ?? [];
    return { key, day: i + 1, total: evts.length, jira: evts.filter(e => e.source === "jira").length, gitlab: evts.filter(e => e.source === "gitlab").length, outlook: evts.filter(e => e.source === "outlook").length };
  });
  const max = Math.max(...days.map(d => d.total), 1);
  const W = 680, H = 140, barW = Math.max(6, Math.floor((W - 20) / daysInMonth) - 2), pad = 10;

  return (
    <svg viewBox={`0 0 ${W} ${H + 24}`} width="100%" style={{ display: "block" }}>
      {/* Grid lines */}
      {[0, 25, 50, 75, 100].map(pct => {
        const yy = pad + (H - pad * 2) * (1 - pct / 100);
        return <line key={pct} x1={pad} x2={W - pad} y1={yy} y2={yy} stroke="#f1f5f9" strokeWidth="1" />;
      })}
      {days.map((d, i) => {
        const x = pad + i * (barW + 2);
        const totalH = ((d.total / max) * (H - pad * 2));
        const jiraH  = ((d.jira  / max) * (H - pad * 2));
        const gitH   = ((d.gitlab/ max) * (H - pad * 2));
        const outH   = ((d.outlook/max) * (H - pad * 2));
        const isSel  = d.key === selected;
        const isWknd = new Date(d.key + "T12:00:00").getDay() % 6 === 0;
        const baseY  = pad + (H - pad * 2);
        return (
          <g key={d.key} onClick={() => onSelect(d.key)} style={{ cursor: "pointer" }}>
            {isSel && <rect x={x - 1} y={pad - 4} width={barW + 2} height={H - pad + 4} fill="#E3183710" rx="3" />}
            {/* Stacked bars */}
            {d.outlook > 0 && <rect x={x} y={baseY - outH} width={barW} height={outH} fill={SRC_COLOR.outlook + (isSel ? "ff" : "cc")} rx="2" />}
            {d.gitlab  > 0 && <rect x={x} y={baseY - outH - gitH} width={barW} height={gitH} fill={SRC_COLOR.gitlab + (isSel ? "ff" : "cc")} rx="2" />}
            {d.jira    > 0 && <rect x={x} y={baseY - outH - gitH - jiraH} width={barW} height={jiraH} fill={SRC_COLOR.jira + (isSel ? "ff" : "cc")} rx="2" />}
            {d.total === 0 && !isWknd && <rect x={x} y={baseY - 3} width={barW} height={3} fill="#e2e8f0" rx="1" />}
            {/* Day label */}
            {(d.day === 1 || d.day % 5 === 0) && (
              <text x={x + barW / 2} y={H + 18} textAnchor="middle" fontSize="9" fill={isSel ? "#E31837" : "#94a3b8"} fontWeight={isSel ? "700" : "400"}>{d.day}</text>
            )}
          </g>
        );
      })}
    </svg>
  );
};

// ── SVG Donut Chart ───────────────────────────────────────────────────────────

/**
 * Diagramme en anneau SVG de la répartition des activités par source (Jira/GitLab/Outlook).
 * `data` est le résumé by_source renvoyé par /calendar/.
 */
const DonutChart: React.FC<{ data: Record<string, number> }> = ({ data }) => {
  const items = (["jira", "gitlab", "outlook"] as const).map(k => ({ key: k, val: data[k] ?? 0, color: SRC_COLOR[k] }));
  const total = items.reduce((s, i) => s + i.val, 0);
  if (total === 0) return <div className="muted" style={{ textAlign: "center", padding: "1rem" }}>Aucune donnée</div>;

  const R = 44, r = 26, cx = 54, cy = 54;
  let angle = -Math.PI / 2;
  const slices = items.map(item => {
    const frac = item.val / total;
    const startAngle = angle;
    angle += frac * 2 * Math.PI;
    const endAngle = angle;
    const x1 = cx + R * Math.cos(startAngle), y1 = cy + R * Math.sin(startAngle);
    const x2 = cx + R * Math.cos(endAngle),   y2 = cy + R * Math.sin(endAngle);
    const xi1 = cx + r * Math.cos(startAngle), yi1 = cy + r * Math.sin(startAngle);
    const xi2 = cx + r * Math.cos(endAngle),   yi2 = cy + r * Math.sin(endAngle);
    const lg = frac > 0.5 ? 1 : 0;
    const path = frac > 0.999 ? "" :
      `M ${x1} ${y1} A ${R} ${R} 0 ${lg} 1 ${x2} ${y2} L ${xi2} ${yi2} A ${r} ${r} 0 ${lg} 0 ${xi1} ${yi1} Z`;
    return { ...item, path, frac };
  });

  return (
    <div style={{ display: "flex", alignItems: "center", gap: "1.25rem" }}>
      <svg viewBox="0 0 108 108" width="108" height="108" style={{ flexShrink: 0 }}>
        {slices.map(s => s.path ? <path key={s.key} d={s.path} fill={s.color} /> : null)}
        <circle cx={cx} cy={cy} r={r - 1} fill="white" />
        <text x={cx} y={cy - 5} textAnchor="middle" fontSize="11" fontWeight="700" fill="#0D1117">{total}</text>
        <text x={cx} y={cy + 8} textAnchor="middle" fontSize="8" fill="#94a3b8">total</text>
      </svg>
      <div style={{ display: "flex", flexDirection: "column", gap: "0.5rem" }}>
        {items.map(item => (
          <div key={item.key} style={{ display: "flex", alignItems: "center", gap: "0.5rem" }}>
            <span style={{ width: 10, height: 10, borderRadius: "50%", background: item.color, flexShrink: 0 }} />
            <span style={{ fontSize: "0.78rem", color: "#64748b", minWidth: 52 }}>{SRC_LABEL[item.key]}</span>
            <span style={{ fontSize: "0.82rem", fontWeight: 700, color: "#0D1117" }}>{item.val}</span>
            <span style={{ fontSize: "0.72rem", color: "#94a3b8" }}>({Math.round((item.val / total) * 100)}%)</span>
          </div>
        ))}
      </div>
    </div>
  );
};

// ── MonthGrid (compact) ───────────────────────────────────────────────────────

/**
 * Mini calendrier mensuel (grille 7 colonnes) affichant un badge du nombre d'activités
 * et un point coloré par source pour chaque jour ayant des événements.
 */
const MonthGrid: React.FC<{ month: string; byDay: Record<string, CalEvent[]>; selected: string | null; onSelect: (d: string) => void }> = ({ month, byDay, selected, onSelect }) => {
  const [year, mo] = month.split("-").map(Number);
  const firstDow = new Date(year, mo - 1, 1).getDay();
  const startOffset = firstDow === 0 ? 6 : firstDow - 1;
  const daysInMonth = new Date(year, mo, 0).getDate();
  const todayStr = new Date().toISOString().slice(0, 10);
  const cells: (number | null)[] = [...Array(startOffset).fill(null), ...Array.from({ length: daysInMonth }, (_, i) => i + 1)];
  while (cells.length % 7 !== 0) cells.push(null);

  return (
    <div className="mgrid">
      {WEEKDAYS.map(d => <div key={d} className="mgrid__dow">{d}</div>)}
      {cells.map((day, i) => {
        if (!day) return <div key={`e${i}`} className="mgrid__cell mgrid__cell--empty" />;
        const dateStr = `${month}-${String(day).padStart(2, "0")}`;
        const events = byDay[dateStr] ?? [];
        const isToday = dateStr === todayStr;
        const isSel = dateStr === selected;
        const sources = [...new Set(events.map(e => e.source))];
        return (
          <div key={dateStr} onClick={() => onSelect(dateStr)}
            className={["mgrid__cell", events.length ? "mgrid__cell--active" : "", isToday ? "mgrid__cell--today" : "", isSel ? "mgrid__cell--selected" : ""].filter(Boolean).join(" ")}>
            <span className="mgrid__num">{day}</span>
            {events.length > 0 && (
              <>
                <div className="mgrid__dots">{sources.map(s => <span key={s} className={`mgrid__dot mgrid__dot--${s}`} />)}</div>
                <span className="mgrid__badge">{events.length}</span>
              </>
            )}
          </div>
        );
      })}
    </div>
  );
};

// ── TimelineModal ─────────────────────────────────────────────────────────────

/**
 * Modale affichant la timeline heure par heure d'un employé pour un jour donné,
 * avec les périodes d'inactivité comblées par l'IA ("AI Inferred").
 * Appelle GET /ai/employee-calendar (backend/app/routers/ai_calendar.py).
 */
const TimelineModal: React.FC<{ employee: string; date: string; onClose: () => void }> = ({ employee, date, onClose }) => {
  const [data, setData] = React.useState<DayTimeline | null>(null);
  const [loading, setLoading] = React.useState(true);
  const [error, setError] = React.useState<string | null>(null);

  // Recharge la timeline à chaque changement d'employé ou de date sélectionnée.
  React.useEffect(() => {
    setLoading(true); setError(null); setData(null);
    fetch(`${API_BASE}/ai/employee-calendar?employee=${employee}&target_date=${date}`)
      .then(r => { if (!r.ok) throw new Error(`HTTP ${r.status}`); return r.json(); })
      .then(setData).catch(e => setError(e.message)).finally(() => setLoading(false));
  }, [employee, date]);

  const srcColor: Record<string, string> = { jira: "#FA7343", gitlab: "#6B4FBB", outlook: "#0078D4" };

  return (
    <div className="timeline-modal-overlay" onClick={onClose}>
      <div className="timeline-modal" onClick={e => e.stopPropagation()}>
        <div className="timeline-modal__header">
          <div>
            <h2 className="timeline-modal__title">Timeline IA — {employee}</h2>
            <p className="timeline-modal__sub">{date} · {data?.summary.display ?? "Chargement…"}</p>
          </div>
          <button className="timeline-modal__close" onClick={onClose}><IconClose size={16} /></button>
        </div>
        {loading && <div className="timeline-modal__body"><div className="ai-skeleton"><span /><span /><span /><span /><span /></div></div>}
        {error && <p className="error" style={{ padding: "2rem" }}>Erreur: {error}</p>}
        {data && (
          <div className="timeline-modal__body">
            <div className="tl-summary-bar">
              <span><IconClock size={14} /> Début: <strong>{data.summary.first_trace_time ?? "—"}</strong></span>
              <span><IconClock size={14} /> Fin: <strong>{data.summary.last_trace_time ?? "—"}</strong></span>
              <span><IconTask size={14} /> Activités: <strong>{data.summary.activity_count}</strong></span>
              <span><IconClock size={14} /> Suivi: <strong>{Math.floor(data.summary.tracked_minutes / 60)}h {data.summary.tracked_minutes % 60}min</strong></span>
            </div>
            <div className="tl-entries">
              {data.timeline.map((entry, i) => {
                const src = entry.source ?? "";
                const isGap = entry.kind !== "activity";
                const color = srcColor[src] ?? "#94a3b8";
                return (
                  <div key={i} className={`tl-entry tl-entry--${isGap ? "gap" : "activity"}`}>
                    <div className="tl-entry__time">
                      <span className="tl-entry__time-start">{entry.time}</span>
                      {entry.end_time && <span className="tl-entry__time-end">→ {entry.end_time}</span>}
                      <span className="tl-entry__dur">{entry.duration_minutes}min</span>
                    </div>
                    <div className="tl-entry__line">
                      <div className="tl-entry__dot" style={{ background: isGap ? "#cbd5e1" : color }} />
                      {i < data.timeline.length - 1 && <div className="tl-entry__connector" />}
                    </div>
                    <div className="tl-entry__content">
                      {!isGap && <span className="tl-entry__source" style={{ background: color + "18", color, borderColor: color }}>{SRC_LABEL[src] ?? src}</span>}
                      {isGap  && <span className="tl-entry__source tl-entry__source--gap">AI Inferred</span>}
                      <div className="tl-entry__title">{entry.title}</div>
                      {entry.issue_key && <span className="pill" style={{ marginTop: "0.25rem" }}>{entry.issue_key}</span>}
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        )}
      </div>
    </div>
  );
};

// ── WorkloadPanel ─────────────────────────────────────────────────────────────

/**
 * Panneau de prédiction de charge de travail par IA (Overloaded/High/Normal/Low) pour
 * un employé et un jour donnés, avec probabilités et indicateurs (réunions, commits...).
 * Appelle POST /ai/daily-report/predict (backend/app/routers/ai_calendar.py, modèle ML).
 */
const WorkloadPanel: React.FC<{ employee: string; date: string | null }> = ({ employee, date }) => {
  const [result, setResult] = React.useState<WorkloadResult | null>(null);
  const [loading, setLoading] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);
  const [showTimeline, setShowTimeline] = React.useState(false);

  // Relance la prédiction ML dès que l'employé ou le jour sélectionné change.
  React.useEffect(() => {
    if (!date || !employee) { setResult(null); return; }
    setLoading(true); setError(null); setResult(null);
    fetch(`${API_BASE}/ai/daily-report/predict`, {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ employee, date }),
    }).then(r => { if (!r.ok) throw new Error(`HTTP ${r.status}`); return r.json(); })
      .then(setResult).catch(e => setError(e.message)).finally(() => setLoading(false));
  }, [employee, date]);

  if (!date) return (
    <div className="wl-empty">
      <div className="wl-empty__icon"><IconAI size={28} /></div>
      <div className="wl-empty__text">Sélectionnez un jour pour voir la prédiction de charge IA</div>
    </div>
  );

  const colors = result ? (WL_COLORS[result.label] ?? WL_COLORS.Normal) : null;
  const ind = result?.indicators;

  return (
    <>
      <div className="wl-panel">
        {loading && <div className="ai-skeleton"><span /><span /><span /></div>}
        {error && <p className="error" style={{ fontSize: "0.8rem" }}>Modèle non chargé</p>}
        {result && colors && (
          <>
            <div className="wl-verdict" style={{ background: colors.bg, borderColor: colors.border }}>
              <span className="wl-verdict__icon"><StatusDot color={colors.text} size={14} /></span>
              <div>
                <div className="wl-verdict__label" style={{ color: colors.text }}>{WL_FR[result.label] ?? result.label}</div>
                <div className="wl-verdict__conf">Confiance : {result.confidence}%</div>
              </div>
            </div>
            <div className="wl-probas">
              {(["Overloaded","High","Normal","Low"] as const).map(lbl => (
                <div key={lbl} className="wl-proba-row">
                  <span style={{ color: WL_COLORS[lbl].text, fontSize: "0.75rem", width: 90 }}>{WL_FR[lbl]}</span>
                  <div className="wl-proba-bar">
                    <div style={{ width: `${result.probabilities[lbl] ?? 0}%`, background: WL_COLORS[lbl].text, height: "100%", borderRadius: "99px" }} />
                  </div>
                  <span style={{ fontSize: "0.75rem", color: "#64748b", width: 32, textAlign: "right" }}>{result.probabilities[lbl] ?? 0}%</span>
                </div>
              ))}
            </div>
            {ind && (
              <div className="wl-indicators">
                {[
                  { Icon: IconMeeting, val: ind.meeting_count,             lbl: "Réunions" },
                  { Icon: IconClock,   val: `${ind.meeting_minutes}m`,     lbl: "En réunion" },
                  { Icon: IconCommit,  val: ind.commit_count,              lbl: "Commits" },
                  { Icon: IconTask,    val: ind.jira_active_tasks,         lbl: "Tâches actives" },
                  { Icon: IconFire,    val: ind.jira_high_priority,        lbl: "Haute priorité" },
                  { Icon: IconChart,   val: `${Math.round(ind.taux_activite * 100)}%`, lbl: "Taux activité" },
                ].map(item => (
                  <div key={item.lbl} className="wi-item">
                    <span className="wi-icon"><item.Icon size={16} /></span>
                    <span className="wi-val">{item.val}</span>
                    <span className="wi-lbl">{item.lbl}</span>
                  </div>
                ))}
              </div>
            )}
            <button className="timeline-open-btn" onClick={() => setShowTimeline(true)}>
              Voir timeline heure par heure <IconArrowRight size={14} />
            </button>
          </>
        )}
      </div>
      {showTimeline && date && <TimelineModal employee={employee} date={date} onClose={() => setShowTimeline(false)} />}
    </>
  );
};

// ── DayPanel ──────────────────────────────────────────────────────────────────

/**
 * Détail des traces d'activité d'un jour sélectionné, avec zone de notes manager
 * (commentaires RH persistés côté backend, liés à l'employé et à la date).
 * Utilise l'API /comments/ (voir backend/app/routers, protégée par token Bearer).
 */
const DayPanel: React.FC<{ day: string | null; events: CalEvent[]; token: string; employeeUsername: string | null }> = ({ day, events, token, employeeUsername }) => {
  const [comments, setComments] = React.useState<DayComment[]>([]);
  const [commentText, setCommentText] = React.useState("");
  const [savingComment, setSavingComment] = React.useState(false);

  // Recharge les notes manager du jour/employé sélectionné.
  React.useEffect(() => {
    setComments([]); setCommentText("");
    if (!day || !employeeUsername) return;
    fetch(`${API_BASE}/comments/?employee_username=${encodeURIComponent(employeeUsername)}&date=${day}`, { headers: { Authorization: `Bearer ${token}` } })
      .then(async r => r.ok ? r.json() : []).then(d => setComments(Array.isArray(d) ? d : [])).catch(() => setComments([]));
  }, [day, employeeUsername, token]);

  // Crée une nouvelle note manager pour le jour courant.
  const addComment = async () => {
    if (!commentText.trim() || !day || !employeeUsername) return;
    setSavingComment(true);
    try {
      const res = await fetch(`${API_BASE}/comments/`, { method: "POST", headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` }, body: JSON.stringify({ employee_username: employeeUsername, date: day, text: commentText.trim() }) });
      if (res.ok) { const c = await res.json(); setComments(prev => [...prev, c]); setCommentText(""); }
    } finally { setSavingComment(false); }
  };
  // Supprime une note manager par id.
  const delComment = async (id: number) => {
    await fetch(`${API_BASE}/comments/${id}`, { method: "DELETE", headers: { Authorization: `Bearer ${token}` } });
    setComments(prev => prev.filter(c => c.id !== id));
  };

  if (!day) return null;

  return (
    <div className="day-events-list">
      {events.length === 0 && <p className="muted" style={{ padding: "0.75rem 0" }}>Aucune activité ce jour.</p>}
      {events.map(e => (
        <div key={e.id} className="ev-item">
          <div className="ev-item__bar" style={{ background: e.color }} />
          <div className="ev-item__body">
            <div style={{ display: "flex", alignItems: "center", gap: "0.5rem", marginBottom: "0.2rem" }}>
              <span className="ev-item__time">{fmtTime(e.start)}</span>
              <span className="pill" style={{ borderColor: e.color, color: e.color, background: e.color + "15" }}>{SRC_LABEL[e.source] ?? e.source}</span>
            </div>
            <div className="ev-item__title">{e.title}</div>
            <div style={{ display: "flex", gap: "0.3rem", flexWrap: "wrap", marginTop: "0.25rem" }}>
              <span className="pill">{e.activity_type}</span>
              {e.project && <span className="pill">{e.project}</span>}
              <span className="pill">{e.duration_minutes}min</span>
            </div>
          </div>
        </div>
      ))}
      {day && employeeUsername && (
        <div className="day-comments">
          <div className="day-comments__header">
            <span>Notes manager</span>
            {comments.length > 0 && <span className="loading-badge">{comments.length}</span>}
          </div>
          {comments.map(c => (
            <div key={c.id} className="day-comment">
              <span className="day-comment__text">{c.text}</span>
              <button className="day-comment__del" onClick={() => delComment(c.id)}>×</button>
            </div>
          ))}
          <div className="day-comment__input-row">
            <input className="day-comment__input" value={commentText} onChange={e => setCommentText(e.target.value)} onKeyDown={e => e.key === "Enter" && addComment()} placeholder="Ajouter une note…" />
            <button className="day-comment__submit" onClick={addComment} disabled={savingComment || !commentText.trim()}>+</button>
          </div>
        </div>
      )}
    </div>
  );
};

// ── DashboardLayout ───────────────────────────────────────────────────────────

/**
 * Composant racine du dashboard manager : navbar + navigation par onglets, et orchestre
 * tous les autres composants ui/ (EmployeeSearch, ComparisonPanel, TeamOverview, HRChat, etc.).
 * Porte aussi l'onglet "Dashboard" (calendrier + charts + IA) qui consomme /calendar/*
 * et /ai/* (backend/app/routers/calendar.py et ai_calendar.py).
 */
export const DashboardLayout: React.FC<{ user: AuthUser; token: string; onLogout: () => void }> = ({ user, token, onLogout }) => {
  const todayMonth = new Date().toISOString().slice(0, 7);
  const [activeTab, setActiveTab] = React.useState<"calendar" | "tasks" | "team" | "compare" | "search" | "teamdash" | "heatmap" | "alerts">("calendar");
  const [chatOpen, setChatOpen] = React.useState(false);
  const [member, setMember] = React.useState("");
  const [month, setMonth] = React.useState(todayMonth);
  const [loading, setLoading] = React.useState(false);
  const [calData, setCalData] = React.useState<CalData | null>(null);
  const [selectedDay, setSelectedDay] = React.useState<string | null>(null);
  const [members, setMembers] = React.useState<Member[]>([]);
  const [sidePanel, setSidePanel] = React.useState<"workload" | "events">("workload");

  // Charge la liste des employés (membres) au montage pour peupler le sélecteur.
  React.useEffect(() => {
    fetch(`${API_BASE}/calendar/members`)
      .then(r => r.json())
      .then(d => {
        const m: Member[] = d.members ?? [];
        setMembers(m);
        // Priorite aux employes issus des synchronisations reelles : ce sont les
        // seuls a avoir des traces sur l'annee courante.
        const defaut = m.find(x => x.team === "pfe-real") ?? m[0];
        if (defaut) setMember(defaut.username);
      })
      .catch(() => {});
  }, []);

  // Récupère les événements calendrier (Jira/GitLab/Outlook) de l'employé pour le mois choisi.
  const fetchCalendar = React.useCallback(async () => {
    if (!member.trim()) return;
    setLoading(true);
    try {
      const url = new URL(`${API_BASE}/calendar/`);
      url.searchParams.set("member", member.trim());
      url.searchParams.set("month", month);
      const res = await fetch(url.toString());
      if (!res.ok) throw new Error();
      setCalData(await res.json());
    } catch { setCalData(null); } finally { setLoading(false); }
  }, [member, month]);

  // Relance la récupération à chaque changement d'employé ou de mois.
  React.useEffect(() => { void fetchCalendar(); }, [fetchCalendar]);

  const selectedEvents = selectedDay && calData ? (calData.by_day[selectedDay] ?? []) : [];
  // L'identite est le username CSV : plus de correspondance approximative sur le libelle.
  const selectedEmployeeUsername = member.trim() || null;
  const bySource = calData?.summary.by_source ?? {};
  const totalMin = calData?.events.reduce((s, e) => s + e.duration_minutes, 0) ?? 0;
  const activeDays = calData ? Object.keys(calData.by_day).length : 0;
  const avgPerDay = activeDays > 0 ? Math.round(totalMin / activeDays) : 0;

  // Regroupe les employés par équipe pour l'affichage du sélecteur (optgroup).
  const byTeam = React.useMemo(() => {
    const map = new Map<string, Member[]>();
    for (const e of members) { const arr = map.get(e.team) ?? []; arr.push(e); map.set(e.team, arr); }
    // L'equipe des donnees reelles en premier : c'est celle qu'on demontre.
    return new Map([...map.entries()].sort((a, b) =>
      a[0] === "pfe-real" ? -1 : b[0] === "pfe-real" ? 1 : a[0].localeCompare(b[0])));
  }, [members]);

  const TABS = [
    { key: "calendar",  Icon: IconDashboard,    label: "Dashboard" },
    { key: "teamdash",  Icon: IconTeam,         label: "Équipes" },
    { key: "heatmap",   Icon: IconCalendarGrid, label: "Heatmap" },
    { key: "alerts",    Icon: IconAlert,        label: "Alertes RH" },
    { key: "search",    Icon: IconSearch,       label: "Recherche" },
    { key: "tasks",     Icon: IconCheck,        label: "Tâches" },
    { key: "team",      Icon: IconList,         label: "Vue Équipe" },
    { key: "compare",   Icon: IconTrend,        label: "Comparaison" },
  ] as const;

  return (
    <div className="app-shell">

      {/* ════════════════════════════════════════════
          TOP NAVBAR
      ════════════════════════════════════════════ */}
      <header className="v-navbar">
        <div className="v-navbar__left">
          {/* Vermeg logo */}
          <div className="v-logo">
            <span className="v-logo__slash">/</span>
            <span className="v-logo__name">vermeg</span>
          </div>
          <div className="v-navbar__sep" />
          <div className="v-navbar__product">
            <span className="v-navbar__product-name">Intelligence des effectifs</span>
            <span className="v-navbar__product-tag">Manager Dashboard</span>
          </div>
        </div>

        <nav className="v-nav">
          {TABS.map(tab => (
            <button
              key={tab.key}
              className={`v-nav__item${activeTab === tab.key ? " v-nav__item--active" : ""}`}
              onClick={() => setActiveTab(tab.key)}
            >
              <span className="v-nav__icon"><tab.Icon size={16} /></span>
              <span>{tab.label}</span>
            </button>
          ))}
        </nav>

        <div className="v-navbar__right">
          <SyncStatusBadge />
          <div className="v-user">
            {user.avatar ? (
              <img src={user.avatar} alt={user.name} className="v-user__avatar" />
            ) : (
              <div className="v-user__avatar v-user__avatar--fallback">{user.name.charAt(0).toUpperCase()}</div>
            )}
            <div className="v-user__info">
              <span className="v-user__name">{user.name}</span>
              <span className="v-user__role">Manager RH</span>
            </div>
            <button className="v-logout" onClick={onLogout}><IconBack size={16} /></button>
          </div>
        </div>
      </header>

      {/* ════════════════════════════════════════════
          PAGE CONTENT
      ════════════════════════════════════════════ */}

      {/* ── Recherche RH ── */}
      {activeTab === "search"   && <main className="v-main"><EmployeeSearch token={token} /></main>}

      {/* ── Team Dashboard ── */}
      {activeTab === "teamdash" && <main className="v-main"><TeamDashboard token={token} /></main>}

      {/* ── Heatmap ── */}
      {activeTab === "heatmap"  && <main className="v-main"><PresenceHeatmap token={token} /></main>}

      {/* ── Alertes RH ── */}
      {activeTab === "alerts"   && <main className="v-main"><HRAlerts token={token} /></main>}

      {/* ── Tâches ── */}
      {activeTab === "tasks" && <main className="v-main"><TaskAssignPanel token={token} /></main>}

      {/* ── Équipe ── */}
      {activeTab === "team"  && <main className="v-main"><TeamOverview token={token} /></main>}

      {/* ── Comparaison ── */}
      {activeTab === "compare" && <main className="v-main"><ComparisonPanel token={token} /></main>}

      {/* ── Tableau de bord (Calendrier) ── */}
      {activeTab === "calendar" && (
        <main className="v-main">

          {/* ── Controls bar ── */}
          <div className="v-controls">
            <div className="v-controls__left">
              <label className="v-ctrl-label">Employé</label>
              {members.length > 0 ? (
                <select className="v-select v-select--wide" value={member} onChange={e => setMember(e.target.value)}>
                  {Array.from(byTeam.entries()).map(([team, emps]) => (
                    <optgroup key={team} label={team === "pfe-real" ? "Données réelles" : team}>
                      {emps.map(e => <option key={e.username} value={e.username}>{e.label}</option>)}
                    </optgroup>
                  ))}
                </select>
              ) : (
                <input className="v-input" value={member} onChange={e => setMember(e.target.value)} placeholder="ex: badreddine.zitouni" />
              )}
              <div className="v-month-nav">
                <button className="v-month-btn" onClick={() => setMonth(shiftMonth(month, -1))}>‹</button>
                <span className="v-month-label">{fmtMonthLabel(month)}</span>
                <button className="v-month-btn" onClick={() => setMonth(shiftMonth(month, 1))}>›</button>
              </div>
              <button className="v-refresh-btn" onClick={() => void fetchCalendar()} disabled={loading}>
                {loading ? "…" : "⟳"}
              </button>
            </div>
          </div>

          {/* ── KPI strip ── */}
          <div className="v-kpi-strip">
            <div className="v-kpi">
              <div className="v-kpi__icon" style={{ background: "#fde8ec", color: "#E31837" }}><IconChart size={18} /></div>
              <div className="v-kpi__body">
                <div className="v-kpi__val">{calData?.summary.total ?? "—"}</div>
                <div className="v-kpi__lbl">Activités ce mois</div>
              </div>
            </div>
            <div className="v-kpi">
              <div className="v-kpi__icon" style={{ background: "#f0fdf4", color: "#059669" }}><IconClock size={18} /></div>
              <div className="v-kpi__body">
                <div className="v-kpi__val">{totalMin > 0 ? `${Math.floor(totalMin / 60)}h${totalMin % 60 > 0 ? ` ${totalMin % 60}m` : ""}` : "—"}</div>
                <div className="v-kpi__lbl">Temps tracé total</div>
              </div>
            </div>
            <div className="v-kpi">
              <div className="v-kpi__icon" style={{ background: "#eff6ff", color: "#2563eb" }}><IconCalendarGrid size={18} /></div>
              <div className="v-kpi__body">
                <div className="v-kpi__val">{activeDays}</div>
                <div className="v-kpi__lbl">Jours actifs</div>
              </div>
            </div>
            <div className="v-kpi">
              <div className="v-kpi__icon" style={{ background: "#fefce8", color: "#ca8a04" }}><IconFire size={18} /></div>
              <div className="v-kpi__body">
                <div className="v-kpi__val">{avgPerDay > 0 ? `${Math.floor(avgPerDay / 60)}h${avgPerDay % 60 > 0 ? ` ${avgPerDay % 60}m` : ""}` : "—"}</div>
                <div className="v-kpi__lbl">Moy. par jour actif</div>
              </div>
            </div>
            {(["jira", "gitlab", "outlook"] as const).map(src => (
              <div key={src} className="v-kpi">
                <div className="v-kpi__icon" style={{ background: SRC_COLOR[src] + "18", color: SRC_COLOR[src] }}>
                  {src === "jira" ? <IconDiamond size={16} /> : src === "gitlab" ? <IconHex size={16} /> : <IconMail size={16} />}
                </div>
                <div className="v-kpi__body">
                  <div className="v-kpi__val" style={{ color: SRC_COLOR[src] }}>{bySource[src] ?? 0}</div>
                  <div className="v-kpi__lbl">{SRC_LABEL[src]}</div>
                </div>
              </div>
            ))}
          </div>

          {/* ── Main grid ── */}
          <div className="v-dash-grid">

            {/* ── Left column ── */}
            <div className="v-dash-left">

              {/* Activity bar chart */}
              <div className="v-card">
                <div className="v-card__head">
                  <div>
                    <div className="v-card__title">Activité quotidienne</div>
                    <div className="v-card__sub">Clics sur les barres pour sélectionner un jour</div>
                  </div>
                  <div className="v-legend">
                    {(["jira","gitlab","outlook"] as const).map(src => (
                      <span key={src} className="v-legend__item">
                        <span style={{ width: 8, height: 8, borderRadius: "50%", background: SRC_COLOR[src], display: "inline-block" }} />
                        {SRC_LABEL[src]}
                      </span>
                    ))}
                  </div>
                </div>
                <div className="v-chart-wrap">
                  {calData ? <BarChart byDay={calData.by_day} month={month} onSelect={setSelectedDay} selected={selectedDay} /> : <div className="muted" style={{ textAlign: "center", padding: "2rem" }}>Aucune donnée</div>}
                </div>
              </div>

              {/* Calendar + Distribution row */}
              <div className="v-cal-dist-row">
                {/* Compact calendar */}
                <div className="v-card v-cal-card">
                  <div className="v-card__head">
                    <div className="v-card__title">Calendrier {fmtMonthLabel(month)}</div>
                    {loading && <span className="loading-badge">Chargement…</span>}
                  </div>
                  {calData ? (
                    <MonthGrid month={month} byDay={calData.by_day} selected={selectedDay} onSelect={setSelectedDay} />
                  ) : !loading ? (
                    <p className="muted">Saisir un employé et actualiser.</p>
                  ) : null}
                </div>

                {/* Source distribution */}
                <div className="v-card v-dist-card">
                  <div className="v-card__head">
                    <div className="v-card__title">Répartition par source</div>
                  </div>
                  <DonutChart data={bySource} />

                  {/* Activity type breakdown */}
                  {calData && calData.events.length > 0 && (
                    <div className="v-activity-types">
                      {Object.entries(
                        calData.events.reduce((acc, e) => {
                          acc[e.activity_type] = (acc[e.activity_type] ?? 0) + 1;
                          return acc;
                        }, {} as Record<string, number>)
                      ).sort((a, b) => b[1] - a[1]).slice(0, 5).map(([type, count]) => (
                        <div key={type} className="v-atype-row">
                          <span className="v-atype-label">{type}</span>
                          <div className="v-atype-bar">
                            <div style={{ width: `${Math.round((count / calData.events.length) * 100)}%`, height: "100%", background: "#E31837", borderRadius: "99px" }} />
                          </div>
                          <span className="v-atype-count">{count}</span>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </div>

              {/* Selected day events */}
              {selectedDay && (
                <div className="v-card">
                  <div className="v-card__head">
                    <div>
                      <div className="v-card__title">
                        {new Date(selectedDay + "T12:00:00").toLocaleDateString("fr-FR", { weekday: "long", day: "numeric", month: "long" })}
                      </div>
                      <div className="v-card__sub">{selectedEvents.length} activité{selectedEvents.length !== 1 ? "s" : ""}</div>
                    </div>
                    <div className="v-seg">
                      <button className={`v-seg__btn${sidePanel === "workload" ? " active" : ""}`} onClick={() => setSidePanel("workload")}><IconAI size={14} /> IA</button>
                      <button className={`v-seg__btn${sidePanel === "events" ? " active" : ""}`} onClick={() => setSidePanel("events")}><IconTask size={14} /> Traces</button>
                    </div>
                  </div>
                  {sidePanel === "events" && <DayPanel day={selectedDay} events={selectedEvents} token={token} employeeUsername={selectedEmployeeUsername} />}
                  {sidePanel === "workload" && (
                    <div>
                      <WorkloadPanel employee={member} date={selectedDay} />
                    </div>
                  )}
                </div>
              )}
            </div>

            {/* ── Right column ── */}
            <div className="v-dash-right">

              {/* Quick stats card */}
              <div className="v-card v-quick-stats">
                <div className="v-card__head"><div className="v-card__title">Analyse rapide</div></div>
                <div className="v-quick-stat-list">
                  <div className="v-qs-item">
                    <span className="v-qs-label">Mois analysé</span>
                    <span className="v-qs-val">{fmtMonthLabel(month)}</span>
                  </div>
                  <div className="v-qs-item">
                    <span className="v-qs-label">Employé sélectionné</span>
                    <span className="v-qs-val" style={{ textTransform: "capitalize" }}>{member || "—"}</span>
                  </div>
                  <div className="v-qs-item">
                    <span className="v-qs-label">Source la + active</span>
                    <span className="v-qs-val" style={{ color: SRC_COLOR[Object.entries(bySource).sort((a, b) => b[1] - a[1])[0]?.[0] ?? "jira"] }}>
                      {SRC_LABEL[Object.entries(bySource).sort((a, b) => b[1] - a[1])[0]?.[0] ?? ""] ?? "—"}
                    </span>
                  </div>
                  <div className="v-qs-item">
                    <span className="v-qs-label">Taux de présence</span>
                    <span className="v-qs-val">{calData ? `${Math.round((activeDays / 22) * 100)}%` : "—"}</span>
                  </div>
                  <div className="v-qs-item">
                    <span className="v-qs-label">Jour sélectionné</span>
                    <span className="v-qs-val">{selectedDay ?? "Aucun"}</span>
                  </div>
                  {selectedDay && (
                    <div className="v-qs-item">
                      <span className="v-qs-label">Activités ce jour</span>
                      <span className="v-qs-val" style={{ color: "#E31837" }}>{selectedEvents.length}</span>
                    </div>
                  )}
                </div>
              </div>

              {/* AI workload (always visible on right) */}
              <div className="v-card">
                <div className="v-card__head">
                  <div>
                    <div className="v-card__title">Prédiction IA de charge</div>
                    <div className="v-card__sub">{member} · {selectedDay ?? "Sélectionner un jour"}</div>
                  </div>
                  <span className="v-ai-badge"><IconAI size={13} /> Analyse par IA</span>
                </div>
                <WorkloadPanel employee={member} date={selectedDay} />
              </div>

              {/* Top active days */}
              {calData && (
                <div className="v-card">
                  <div className="v-card__head"><div className="v-card__title">Jours les + actifs</div></div>
                  <div className="v-top-days">
                    {Object.entries(calData.by_day)
                      .sort((a, b) => b[1].length - a[1].length)
                      .slice(0, 5)
                      .map(([date, evts], i) => (
                        <div key={date} className="v-top-day" onClick={() => setSelectedDay(date)} style={{ cursor: "pointer" }}>
                          <span className="v-top-day__rank" style={{ color: i === 0 ? "#E31837" : "#94a3b8" }}>#{i + 1}</span>
                          <span className="v-top-day__date">{new Date(date + "T12:00:00").toLocaleDateString("fr-FR", { weekday: "short", day: "numeric", month: "short" })}</span>
                          <div className="v-top-day__bar">
                            <div style={{ width: `${Math.round((evts.length / (Object.values(calData.by_day).sort((a, b) => b.length - a.length)[0]?.length ?? 1)) * 100)}%`, height: "100%", background: "#E31837", borderRadius: "99px" }} />
                          </div>
                          <span className="v-top-day__count">{evts.length}</span>
                        </div>
                      ))}
                  </div>
                </div>
              )}
            </div>
          </div>
        </main>
      )}

      <footer className="v-footer">
        <span>© 2026 <strong>Vermeg</strong> — Plateforme d'intelligence des effectifs</span>
        <span>PFE · Badr Zitouni</span>
      </footer>

      {/* ── Floating Chat Button + Panel ── */}
      <div className={`chat-float${chatOpen ? " chat-float--open" : ""}`}>
        {chatOpen && (
          <div className="chat-float__panel">
            <div className="chat-float__panel-header">
              <span className="chat-float__panel-title"><IconAI size={16} /> ARIA — Assistant RH IA</span>
              <button className="chat-float__close" onClick={() => setChatOpen(false)}><IconClose size={15} /></button>
            </div>
            <div className="chat-float__panel-body">
              <HRChat token={token} />
            </div>
          </div>
        )}
        <button
          className={`chat-float__btn${chatOpen ? "" : " chat-float__btn--pulse"}`}
          onClick={() => setChatOpen(o => !o)}
          title="Assistant IA RH"
        >
          {chatOpen ? <IconClose size={20} /> : <IconAI size={22} />}
        </button>
      </div>
    </div>
  );
};
