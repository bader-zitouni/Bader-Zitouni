import React from "react";
import {
  IconClose, IconStar, IconChart, IconClock, IconCalendarGrid, IconFire,
  IconTarget, IconIdea, IconArrowRight, IconArrowUp, IconArrowDown, IconSearch,
  StatusDot,
} from "./Icons";

const API_BASE = (import.meta as any).env?.VITE_API_BASE_URL ?? "http://127.0.0.1:8000";

// ── Types ──────────────────────────────────────────────────────────────────────

type AlertObj = { level: string; label: string; color: string };

type OverviewRow = {
  resource_id: number;
  label: string;
  full_name: string;
  team: string;
  is_lead: boolean;
  total_activities: number;
  total_minutes: number;
  active_days: number;
  work_days: number;
  avg_min_per_day: number;
  by_source: { jira: number; gitlab: number; outlook: number };
  alert: AlertObj;
};

// ── Constants ──────────────────────────────────────────────────────────────────

const ALERT_COLOR: Record<string, { bg: string; border: string; text: string; dot: string }> = {
  overloaded: { bg: "#fef2f2", border: "#fca5a5", text: "#dc2626", dot: "#dc2626" },
  high:       { bg: "#fff7ed", border: "#fdba74", text: "#ea580c", dot: "#ea580c" },
  normal:     { bg: "#f0fdf4", border: "#86efac", text: "#16a34a", dot: "#16a34a" },
  low:        { bg: "#f8fafc", border: "#cbd5e1", text: "#64748b", dot: "#94a3b8" },
};
// Palette couleur associée au niveau d'alerte de charge (overloaded/high/normal/low).
function alertColor(a: AlertObj) { return ALERT_COLOR[a.level] ?? ALERT_COLOR.normal; }
// Pastille de statut associée au niveau d'alerte de charge.
function alertDot(a: AlertObj) { return <StatusDot color={(ALERT_COLOR[a.level] ?? ALERT_COLOR.normal).dot} />; }
const SRC_COLOR: Record<string, string> = { jira: "#FA7343", gitlab: "#6B4FBB", outlook: "#0078D4" };
const SRC_LABEL: Record<string, string> = { jira: "Jira", gitlab: "GitLab", outlook: "Outlook" };

// Formate des minutes en "Xh Ym" pour l'affichage.
function fmtMin(min: number) {
  const h = Math.floor(min / 60), m = min % 60;
  return h > 0 ? `${h}h${m > 0 ? ` ${m}m` : ""}` : `${m}m`;
}
// Convertit une clé "YYYY-MM" en libellé mois/année lisible en français.
function fmtMonth(yyyyMm: string) {
  return new Date(yyyyMm + "-15").toLocaleString("fr-FR", { month: "long", year: "numeric" });
}
// Décale une clé "YYYY-MM" de `delta` mois (navigation période).
function shiftMonth(yyyyMm: string, delta: number) {
  const [y, m] = yyyyMm.split("-").map(Number);
  const d = new Date(y, m - 1 + delta, 1);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`;
}
// Score de développement (0-100) : pondère GitLab (x3) > Jira (x2) > Outlook (x0.5),
// reflète l'implication technique plutôt que la simple quantité d'activité.
function devScore(row: OverviewRow) {
  const raw = (row.by_source.gitlab ?? 0) * 3 + (row.by_source.jira ?? 0) * 2 + (row.by_source.outlook ?? 0) * 0.5;
  return Math.min(100, Math.round(raw / 6));
}
// Taux de présence = jours actifs / jours ouvrés du mois, en pourcentage.
function presenceRate(row: OverviewRow) {
  return row.work_days > 0 ? Math.round((row.active_days / row.work_days) * 100) : 0;
}

// ── Employee Detail Modal ──────────────────────────────────────────────────────

/**
 * Modale de détail d'un employé : KPIs, répartition par source, jauge de dev score
 * et barre de présence mensuelle. Alimentée par la ligne `row` déjà chargée par
 * EmployeeSearch (endpoint /ai/csv-overview, backend/app/routers/ai_calendar.py).
 */
const EmployeeDetailModal: React.FC<{ row: OverviewRow; month: string; onClose: () => void }> = ({ row, month, onClose }) => {
  const ac = alertColor(row.alert);
  const score = devScore(row);
  const presence = presenceRate(row);
  const totalSrc = (row.by_source.jira ?? 0) + (row.by_source.gitlab ?? 0) + (row.by_source.outlook ?? 0);

  const initials = row.full_name.split(" ").map(p => p[0]).slice(0, 2).join("").toUpperCase();

  return (
    <div className="emp-modal-overlay" onClick={onClose}>
      <div className="emp-modal" onClick={e => e.stopPropagation()}>

        {/* Header */}
        <div className="emp-modal__header" style={{ background: "#0D1117" }}>
          <div className="emp-modal__avatar">{initials}</div>
          <div className="emp-modal__meta">
            <h2 className="emp-modal__name">{row.full_name}</h2>
            <div className="emp-modal__badges">
              <span className="emp-modal__team-badge">{row.team}</span>
              {row.is_lead && <span className="emp-modal__lead-badge"><IconStar size={11} /> Team Lead</span>}
            </div>
            <div className="emp-modal__id">@{row.label} · {fmtMonth(month)}</div>
          </div>
          <div className="emp-modal__alert" style={{ background: ac.bg, border: `1.5px solid ${ac.border}`, color: ac.text }}>
            {alertDot(row.alert)} {row.alert.label}
          </div>
          <button className="emp-modal__close" onClick={onClose}><IconClose size={16} /></button>
        </div>

        {/* Body */}
        <div className="emp-modal__body">

          {/* KPI row */}
          <div className="emp-modal__kpis">
            {[
              { Icon: IconChart, val: row.total_activities, lbl: "Activités" },
              { Icon: IconClock, val: fmtMin(row.total_minutes), lbl: "Temps tracé" },
              { Icon: IconCalendarGrid, val: row.active_days, lbl: "Jours actifs" },
              { Icon: IconFire, val: fmtMin(row.avg_min_per_day), lbl: "Moy/jour" },
              { Icon: IconTarget, val: `${presence}%`, lbl: "Présence" },
              { Icon: IconIdea, val: `${score}/100`, lbl: "Dev Score" },
            ].map(k => (
              <div key={k.lbl} className="emp-kpi">
                <div className="emp-kpi__icon"><k.Icon size={16} /></div>
                <div className="emp-kpi__val">{k.val}</div>
                <div className="emp-kpi__lbl">{k.lbl}</div>
              </div>
            ))}
          </div>

          <div className="emp-modal__cols">
            {/* Left: sources breakdown */}
            <div className="emp-detail-card">
              <div className="emp-detail-card__title">Répartition par source</div>
              {(["jira", "gitlab", "outlook"] as const).map(src => {
                const cnt = row.by_source[src] ?? 0;
                const pct = totalSrc > 0 ? Math.round((cnt / totalSrc) * 100) : 0;
                return (
                  <div key={src} className="emp-src-row">
                    <span className="emp-src-dot" style={{ background: SRC_COLOR[src] }} />
                    <span className="emp-src-label">{SRC_LABEL[src]}</span>
                    <div className="emp-src-bar">
                      <div style={{ width: `${pct}%`, height: "100%", background: SRC_COLOR[src], borderRadius: "99px", transition: "width 0.4s" }} />
                    </div>
                    <span className="emp-src-cnt">{cnt}</span>
                    <span className="emp-src-pct">{pct}%</span>
                  </div>
                );
              })}
            </div>

            {/* Right: workload gauge + dev score */}
            <div className="emp-detail-card">
              <div className="emp-detail-card__title">Score de développement</div>
              <div className="emp-gauge-wrap">
                <svg viewBox="0 0 120 70" width="160" height="95">
                  {/* Background arc */}
                  <path d="M 10 65 A 50 50 0 0 1 110 65" fill="none" stroke="#f1f5f9" strokeWidth="12" strokeLinecap="round" />
                  {/* Colored arc */}
                  <path
                    d="M 10 65 A 50 50 0 0 1 110 65"
                    fill="none"
                    stroke={score >= 70 ? "#16a34a" : score >= 40 ? "#ea580c" : "#dc2626"}
                    strokeWidth="12"
                    strokeLinecap="round"
                    strokeDasharray={`${(score / 100) * 157} 157`}
                  />
                  <text x="60" y="58" textAnchor="middle" fontSize="20" fontWeight="800" fill="#0D1117">{score}</text>
                  <text x="60" y="70" textAnchor="middle" fontSize="9" fill="#94a3b8">/100</text>
                </svg>
              </div>

              <div className="emp-detail-card__title" style={{ marginTop: "1rem" }}>Charge de travail</div>
              <div className="emp-wl-info" style={{ background: ac.bg, borderColor: ac.border }}>
                <span style={{ color: ac.text, fontWeight: 700 }}>{alertDot(row.alert)} {row.alert.label}</span>
                <span style={{ color: "#64748b", fontSize: "0.78rem" }}>
                  {row.avg_min_per_day > 528 ? "Surcharge critique détectée"
                    : row.avg_min_per_day > 360 ? "Charge élevée, surveiller"
                    : row.avg_min_per_day > 144 ? "Charge normale"
                    : "Sous-activité potentielle"}
                </span>
              </div>
            </div>
          </div>

          {/* Presence timeline bar */}
          <div className="emp-detail-card" style={{ marginTop: "1rem" }}>
            <div className="emp-detail-card__title">Présence mensuelle — {fmtMonth(month)}</div>
            <div className="emp-presence-bar">
              <div className="emp-presence-fill" style={{ width: `${presence}%`, background: presence >= 80 ? "#16a34a" : presence >= 50 ? "#ea580c" : "#dc2626" }} />
            </div>
            <div className="emp-presence-meta">
              <span>{row.active_days} jours actifs / {row.work_days} jours ouvrés</span>
              <span style={{ fontWeight: 700, color: presence >= 80 ? "#16a34a" : "#ea580c" }}>{presence}%</span>
            </div>
          </div>

        </div>
      </div>
    </div>
  );
};

// ── Employee Card ─────────────────────────────────────────────────────────────

/**
 * Carte résumé d'un employé dans la grille de résultats (stats clés + mini répartition
 * par source). Le clic ouvre EmployeeDetailModal via le callback onClick.
 */
const EmployeeCard: React.FC<{ row: OverviewRow; onClick: () => void }> = ({ row, onClick }) => {
  const ac = alertColor(row.alert);
  const score = devScore(row);
  const presence = presenceRate(row);
  const initials = row.full_name.split(" ").map(p => p[0]).slice(0, 2).join("").toUpperCase();

  return (
    <div className="emp-card" onClick={onClick}>
      <div className="emp-card__top">
        <div className="emp-card__avatar">{initials}</div>
        <div className="emp-card__info">
          <div className="emp-card__name">{row.full_name}</div>
          <div className="emp-card__sub">
            <span className="emp-card__team">{row.team}</span>
            {row.is_lead && <span className="emp-card__lead"><IconStar size={10} /> Lead</span>}
          </div>
          <div className="emp-card__username">@{row.label}</div>
        </div>
        <div className="emp-card__alert" style={{ background: ac.bg, color: ac.text, borderColor: ac.border }}>
          {alertDot(row.alert)}
        </div>
      </div>

      <div className="emp-card__stats">
        <div className="emp-card__stat">
          <span className="emp-card__stat-val">{row.total_activities}</span>
          <span className="emp-card__stat-lbl">activités</span>
        </div>
        <div className="emp-card__stat">
          <span className="emp-card__stat-val">{fmtMin(row.total_minutes)}</span>
          <span className="emp-card__stat-lbl">tracé</span>
        </div>
        <div className="emp-card__stat">
          <span className="emp-card__stat-val">{presence}%</span>
          <span className="emp-card__stat-lbl">présence</span>
        </div>
        <div className="emp-card__stat">
          <span className="emp-card__stat-val" style={{ color: score >= 70 ? "#16a34a" : score >= 40 ? "#ea580c" : "#dc2626" }}>{score}</span>
          <span className="emp-card__stat-lbl">score</span>
        </div>
      </div>

      {/* Mini source bars */}
      <div className="emp-card__sources">
        {(["jira", "gitlab", "outlook"] as const).map(src => (
          <div key={src} className="emp-card__src-pill" style={{ background: SRC_COLOR[src] + "18", color: SRC_COLOR[src] }}>
            <span>{SRC_LABEL[src]}</span>
            <strong>{row.by_source[src] ?? 0}</strong>
          </div>
        ))}
      </div>

      <div className="emp-card__footer">
        <span className="emp-card__presence-bar">
          <span style={{ width: `${presence}%`, background: presence >= 80 ? "#16a34a" : "#ea580c" }} />
        </span>
        <span className="emp-card__cta">Voir le profil <IconArrowRight size={12} /></span>
      </div>
    </div>
  );
};

// ── EmployeeSearch (main) ──────────────────────────────────────────────────────

/**
 * Page "Recherche RH" : recherche, filtrage (équipe, niveau de charge, team lead) et tri
 * des employés, avec autocomplétion. Consomme GET /ai/csv-overview?month=... (backend/app/routers/ai_calendar.py).
 * Rendue dans l'onglet "search" de DashboardLayout.tsx.
 */
export const EmployeeSearch: React.FC<{ token: string }> = () => {
  const [month, setMonth] = React.useState("2024-10");
  const [data, setData] = React.useState<OverviewRow[]>([]);
  const [loading, setLoading] = React.useState(false);

  // Filters
  const [search, setSearch] = React.useState("");
  const [teamFilter, setTeamFilter] = React.useState("all");
  const [alertFilter, setAlertFilter] = React.useState("all");
  const [leadOnly, setLeadOnly] = React.useState(false);
  const [sortBy, setSortBy] = React.useState<"name" | "activities" | "score" | "presence" | "minutes">("activities");
  const [sortDir, setSortDir] = React.useState<"desc" | "asc">("desc");

  // Autocomplete
  const [showSuggestions, setShowSuggestions] = React.useState(false);
  const searchRef = React.useRef<HTMLDivElement>(null);

  const [selected, setSelected] = React.useState<OverviewRow | null>(null);

  // Recharge la liste complète des employés (avec stats/alertes) à chaque changement de mois.
  React.useEffect(() => {
    setLoading(true);
    fetch(`${API_BASE}/ai/csv-overview?month=${month}`)
      .then(r => r.json())
      .then((d: any) => {
        const members = Array.isArray(d) ? d : (d.members ?? []);
        setData(members);
      })
      .catch(() => setData([]))
      .finally(() => setLoading(false));
  }, [month]);

  // Close suggestions on outside click
  React.useEffect(() => {
    const handler = (e: MouseEvent) => {
      if (searchRef.current && !searchRef.current.contains(e.target as Node)) {
        setShowSuggestions(false);
      }
    };
    document.addEventListener("mousedown", handler);
    return () => document.removeEventListener("mousedown", handler);
  }, []);

  // Liste des équipes distinctes présentes dans les données, pour le filtre "Équipe".
  const teams = React.useMemo(() => {
    const s = new Set(data.map(r => r.team));
    return Array.from(s).sort();
  }, [data]);

  // Live suggestions: top 8 matches on name/username/team
  const suggestions = React.useMemo(() => {
    if (!search.trim()) return [];
    const q = search.trim().toLowerCase();
    return data
      .filter(r =>
        r.full_name.toLowerCase().includes(q) ||
        r.label.toLowerCase().includes(q) ||
        r.team.toLowerCase().includes(q)
      )
      .slice(0, 8);
  }, [search, data]);

  // Applique recherche texte + filtres (équipe, niveau d'alerte, team lead) puis tri sur les données brutes.
  const filtered = React.useMemo(() => {
    let rows = [...data];
    if (search.trim()) {
      const q = search.trim().toLowerCase();
      rows = rows.filter(r =>
        r.full_name.toLowerCase().includes(q) ||
        r.label.toLowerCase().includes(q) ||
        r.team.toLowerCase().includes(q)
      );
    }
    if (teamFilter !== "all") rows = rows.filter(r => r.team === teamFilter);
    if (alertFilter !== "all") rows = rows.filter(r => r.alert.level === alertFilter.toLowerCase());
    if (leadOnly) rows = rows.filter(r => r.is_lead);
    rows.sort((a, b) => {
      let va = 0, vb = 0;
      if (sortBy === "name") { return sortDir === "asc" ? a.full_name.localeCompare(b.full_name) : b.full_name.localeCompare(a.full_name); }
      if (sortBy === "activities") { va = a.total_activities; vb = b.total_activities; }
      if (sortBy === "score") { va = devScore(a); vb = devScore(b); }
      if (sortBy === "presence") { va = presenceRate(a); vb = presenceRate(b); }
      if (sortBy === "minutes") { va = a.total_minutes; vb = b.total_minutes; }
      return sortDir === "desc" ? vb - va : va - vb;
    });
    return rows;
  }, [data, search, teamFilter, alertFilter, leadOnly, sortBy, sortDir]);

  // Change la colonne de tri, ou inverse la direction si on reclique la même colonne.
  const toggleSort = (col: typeof sortBy) => {
    if (sortBy === col) setSortDir(d => d === "desc" ? "asc" : "desc");
    else { setSortBy(col); setSortDir("desc"); }
  };
  // Flèche indicative affichée sur le chip de tri actif.
  const sortIcon = (col: typeof sortBy) => sortBy !== col ? null : (sortDir === "desc" ? <IconArrowDown size={11} /> : <IconArrowUp size={11} />);

  // Summary stats
  const overloadedCount = filtered.filter(r => r.alert.level === "overloaded").length;
  const highCount = filtered.filter(r => r.alert.level === "high").length;
  const leadsCount = filtered.filter(r => r.is_lead).length;
  const avgScore = filtered.length > 0 ? Math.round(filtered.reduce((s, r) => s + devScore(r), 0) / filtered.length) : 0;

  return (
    <div className="emp-search-page">

      {/* ── Filter bar ── */}
      <div className="emp-search-bar">
        <div className="emp-search-bar__title">
          <span className="emp-search-bar__icon"><IconSearch size={20} /></span>
          <div>
            <div className="emp-search-bar__label">Recherche & Filtres RH</div>
            <div className="emp-search-bar__sub">Trouvez, analysez et comparez vos employés en un clic</div>
          </div>
        </div>

        <div className="emp-search-bar__controls">
          {/* Month */}
          <div className="emp-filter-group">
            <label className="emp-filter-label">Période</label>
            <div className="emp-month-nav">
              <button className="v-month-btn" onClick={() => setMonth(shiftMonth(month, -1))}>‹</button>
              <span className="v-month-label">{fmtMonth(month)}</span>
              <button className="v-month-btn" onClick={() => setMonth(shiftMonth(month, 1))}>›</button>
            </div>
          </div>

          {/* Name search with live autocomplete */}
          <div className="emp-filter-group emp-filter-group--grow" ref={searchRef} style={{ position: "relative" }}>
            <label className="emp-filter-label">Rechercher</label>
            <div className="emp-search-input-wrap">
              <span className="emp-search-icon"><IconSearch size={15} /></span>
              <input
                className="emp-search-input"
                placeholder="Nom, prénom, username, équipe…"
                value={search}
                onChange={e => { setSearch(e.target.value); setShowSuggestions(true); }}
                onFocus={() => setShowSuggestions(true)}
                autoComplete="off"
              />
              {search && (
                <button className="emp-search-clear" onClick={() => { setSearch(""); setShowSuggestions(false); }}><IconClose size={12} /></button>
              )}
            </div>
            {/* Autocomplete dropdown */}
            {showSuggestions && suggestions.length > 0 && (
              <div className="emp-autocomplete">
                {suggestions.map(row => {
                  const ac = alertColor(row.alert);
                  const initials = row.full_name.split(" ").map(p => p[0]).slice(0, 2).join("").toUpperCase();
                  return (
                    <div
                      key={row.resource_id}
                      className="emp-autocomplete__item"
                      onMouseDown={() => {
                        setSearch(row.full_name);
                        setShowSuggestions(false);
                      }}
                    >
                      <div className="emp-autocomplete__avatar">{initials}</div>
                      <div className="emp-autocomplete__info">
                        <span className="emp-autocomplete__name">{row.full_name}</span>
                        <span className="emp-autocomplete__meta">
                          <span className="emp-autocomplete__team">{row.team}</span>
                          {row.is_lead && <span className="emp-autocomplete__lead"><IconStar size={10} /> Lead</span>}
                        </span>
                      </div>
                      <div className="emp-autocomplete__right">
                        <span className="emp-autocomplete__alert" style={{ color: ac.text }}>{alertDot(row.alert)}</span>
                        <span className="emp-autocomplete__score">{devScore(row)}/100</span>
                      </div>
                    </div>
                  );
                })}
                {data.filter(r => {
                  const q = search.trim().toLowerCase();
                  return r.full_name.toLowerCase().includes(q) || r.label.toLowerCase().includes(q) || r.team.toLowerCase().includes(q);
                }).length > 8 && (
                  <div className="emp-autocomplete__more">
                    +{data.filter(r => {
                      const q = search.trim().toLowerCase();
                      return r.full_name.toLowerCase().includes(q) || r.label.toLowerCase().includes(q) || r.team.toLowerCase().includes(q);
                    }).length - 8} autres résultats dans la grille
                  </div>
                )}
              </div>
            )}
          </div>

          {/* Team */}
          <div className="emp-filter-group">
            <label className="emp-filter-label">Équipe</label>
            <select className="v-select" value={teamFilter} onChange={e => setTeamFilter(e.target.value)}>
              <option value="all">Toutes les équipes</option>
              {teams.map(t => <option key={t} value={t}>{t}</option>)}
            </select>
          </div>

          {/* Alert */}
          <div className="emp-filter-group">
            <label className="emp-filter-label">Charge</label>
            <select className="v-select" value={alertFilter} onChange={e => setAlertFilter(e.target.value)}>
              <option value="all">Tous niveaux</option>
              <option value="Overloaded">Surchargés</option>
              <option value="High">Charge haute</option>
              <option value="Normal">Normal</option>
              <option value="Low">Faible</option>
            </select>
          </div>

          {/* Sort */}
          <div className="emp-filter-group">
            <label className="emp-filter-label">Trier par</label>
            <select className="v-select" value={sortBy} onChange={e => setSortBy(e.target.value as any)}>
              <option value="activities">Activités</option>
              <option value="score">Dev Score</option>
              <option value="presence">Présence</option>
              <option value="minutes">Temps tracé</option>
              <option value="name">Nom</option>
            </select>
          </div>

          {/* Lead toggle */}
          <div className="emp-filter-group">
            <label className="emp-filter-label">Rôle</label>
            <button
              className={`emp-lead-toggle${leadOnly ? " emp-lead-toggle--on" : ""}`}
              onClick={() => setLeadOnly(v => !v)}
            >
              <IconStar size={12} /> {leadOnly ? "Team Leads" : "Tous"}
            </button>
          </div>
        </div>
      </div>

      {/* ── Summary strip ── */}
      <div className="emp-summary-strip">
        <div className="emp-summary-item">
          <span className="emp-summary-val">{filtered.length}</span>
          <span className="emp-summary-lbl">employés trouvés</span>
        </div>
        <div className="emp-summary-sep" />
        <div className="emp-summary-item">
          <span className="emp-summary-val" style={{ color: "#dc2626" }}>{overloadedCount}</span>
          <span className="emp-summary-lbl"><StatusDot color="#dc2626" size={8} /> surchargés</span>
        </div>
        <div className="emp-summary-sep" />
        <div className="emp-summary-item">
          <span className="emp-summary-val" style={{ color: "#ea580c" }}>{highCount}</span>
          <span className="emp-summary-lbl"><StatusDot color="#ea580c" size={8} /> charge haute</span>
        </div>
        <div className="emp-summary-sep" />
        <div className="emp-summary-item">
          <span className="emp-summary-val" style={{ color: "#6B4FBB" }}>{leadsCount}</span>
          <span className="emp-summary-lbl"><IconStar size={9} /> team leads</span>
        </div>
        <div className="emp-summary-sep" />
        <div className="emp-summary-item">
          <span className="emp-summary-val">{avgScore}/100</span>
          <span className="emp-summary-lbl">score moyen</span>
        </div>
        {loading && <div className="emp-summary-sep" />}
        {loading && <div className="emp-summary-item"><span className="loading-badge">Chargement…</span></div>}
      </div>

      {/* ── Sort chips ── */}
      <div className="emp-sort-chips">
        <span className="emp-sort-label">Tri rapide :</span>
        {(["activities", "score", "presence", "minutes", "name"] as const).map(col => (
          <button
            key={col}
            className={`emp-sort-chip${sortBy === col ? " emp-sort-chip--active" : ""}`}
            onClick={() => toggleSort(col)}
          >
            {col === "activities" ? "Activités" : col === "score" ? "Dev Score" : col === "presence" ? "Présence" : col === "minutes" ? "Temps" : "Nom"}
            {sortIcon(col)}
          </button>
        ))}
        <span style={{ marginLeft: "auto", fontSize: "0.78rem", color: "#94a3b8" }}>
          {filtered.length} résultat{filtered.length !== 1 ? "s" : ""}
        </span>
      </div>

      {/* ── Employee grid ── */}
      {filtered.length === 0 && !loading && (
        <div className="emp-empty">
          <div className="emp-empty__icon"><IconSearch size={40} /></div>
          <div className="emp-empty__text">Aucun employé trouvé avec ces critères</div>
          <button className="emp-empty__reset" onClick={() => { setSearch(""); setTeamFilter("all"); setAlertFilter("all"); setLeadOnly(false); }}>
            Réinitialiser les filtres
          </button>
        </div>
      )}

      <div className="emp-grid">
        {filtered.map(row => (
          <EmployeeCard key={row.resource_id} row={row} onClick={() => setSelected(row)} />
        ))}
      </div>

      {/* ── Detail modal ── */}
      {selected && <EmployeeDetailModal row={selected} month={month} onClose={() => setSelected(null)} />}
    </div>
  );
};
