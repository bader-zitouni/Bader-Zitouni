import React from "react";
import { IconSearch, IconEdit, IconWarning, IconClock, IconArrowRight, IconBack, IconCheck, IconClose } from "./Icons";

const API_BASE = (import.meta as any).env?.VITE_API_BASE_URL ?? "http://127.0.0.1:8000";

type AiEmployee = { username: string; first: string; last: string; team: string; is_lead: string };

type Task = {
  id: number;
  employee_username: string | null;
  resource_label: string | null;
  manager_email: string;
  title: string;
  description: string | null;
  due_date: string | null;
  priority: "low" | "medium" | "high" | "urgent";
  status: "todo" | "in_progress" | "done" | "cancelled";
  created_at: string;
};

const PRIORITY_META: Record<string, { label: string; color: string; icon: string; bg: string }> = {
  low:    { label: "Basse",   color: "#6b7280", icon: "↓", bg: "#f9fafb" },
  medium: { label: "Moyenne", color: "#2563eb", icon: "→", bg: "#eff6ff" },
  high:   { label: "Haute",   color: "#d97706", icon: "↑", bg: "#fffbeb" },
  urgent: { label: "Urgente", color: "#dc2626", icon: "‼", bg: "#fff1f2" },
};

const COLUMNS: Array<{ key: Task["status"]; label: string; color: string; icon: string }> = [
  { key: "todo",        label: "À faire",  color: "#64748b", icon: "○" },
  { key: "in_progress", label: "En cours", color: "#2563eb", icon: "◑" },
  { key: "done",        label: "Terminé",  color: "#059669", icon: "✓" },
  { key: "cancelled",   label: "Annulé",   color: "#9ca3af", icon: "✗" },
];

// Détermine si une tâche est en retard (échéance dépassée, hors tâches terminées/annulées)
function isOverdue(due: string | null, status: string) {
  if (!due || status === "done" || status === "cancelled") return false;
  return new Date(due) < new Date(new Date().toISOString().slice(0, 10));
}
// Détermine si l'échéance approche (moins de 3 jours) pour afficher un avertissement visuel
function isDueSoon(due: string | null, status: string) {
  if (!due || status === "done" || status === "cancelled") return false;
  const diff = new Date(due).getTime() - Date.now();
  return diff >= 0 && diff < 3 * 86400000;
}
// Formate une date ISO en libellé français lisible (ex. "3 janv. 2026")
function fmtDate(iso: string) {
  return new Date(iso + "T00:00:00").toLocaleDateString("fr-FR", { day: "numeric", month: "short", year: "numeric" });
}

const BLANK_FORM = { employee_username: "", employee_display: "", title: "", description: "", due_date: "", priority: "medium" as Task["priority"] };

/**
 * Panneau de gestion des tâches manuelles (Kanban) assignées par le manager aux employés.
 * Consomme les endpoints /ai/employees et /tasks/manual/ du backend (backend/app/routers/*)
 * pour créer, filtrer, déplacer (changement de statut) et supprimer des tâches.
 * @param token Jeton d'authentification Bearer utilisé pour toutes les requêtes API.
 */
export const TaskAssignPanel: React.FC<{ token: string }> = ({ token }) => {
  const [employees,   setEmployees]   = React.useState<AiEmployee[]>([]);
  const [tasks,       setTasks]       = React.useState<Task[]>([]);
  const [loading,     setLoading]     = React.useState(false);
  const [error,       setError]       = React.useState<string | null>(null);
  const [filterEmp,   setFilterEmp]   = React.useState("");
  const [filterPrio,  setFilterPrio]  = React.useState("");
  const [search,      setSearch]      = React.useState("");
  const [showModal,   setShowModal]   = React.useState(false);
  const [editing,     setEditing]     = React.useState<Task | null>(null);
  const [form,        setForm]        = React.useState({ ...BLANK_FORM });
  const [saving,      setSaving]      = React.useState(false);
  const [modalErr,    setModalErr]    = React.useState<string | null>(null);

  const auth = { Authorization: `Bearer ${token}` };
  const today = new Date().toISOString().slice(0, 10);

  /* Load real employees from CSV */
  React.useEffect(() => {
    fetch(`${API_BASE}/ai/employees`, { headers: auth }).then(r => r.json())
      .then((rows: AiEmployee[]) => {
        setEmployees(rows);
        if (rows.length > 0) {
          const e = rows[0];
          setForm(f => ({ ...f, employee_username: e.username, employee_display: `${e.first} ${e.last}` }));
        }
      }).catch(() => {});
  }, [token]);

  // Récupère la liste des tâches depuis l'API, filtrée par employé si sélectionné
  const fetchTasks = React.useCallback(async () => {
    setLoading(true);
    try {
      const url = new URL(`${API_BASE}/tasks/manual/`);
      if (filterEmp) url.searchParams.set("employee_username", filterEmp);
      const r = await fetch(url.toString(), { headers: auth });
      if (!r.ok) throw new Error();
      setTasks(await r.json());
    } catch { setError("Impossible de charger les tâches."); }
    finally { setLoading(false); }
  }, [token, filterEmp]);

  React.useEffect(() => { void fetchTasks(); }, [fetchTasks]);

  // Ouvre la modale en mode création : réinitialise le formulaire et présélectionne le premier employé
  const openCreate = () => {
    setEditing(null);
    const e = employees[0];
    setForm({ ...BLANK_FORM, employee_username: e?.username ?? "", employee_display: e ? `${e.first} ${e.last}` : "" });
    setModalErr(null);
    setShowModal(true);
  };

  // Ouvre la modale en mode édition, pré-remplie avec les valeurs de la tâche sélectionnée
  const openEdit = (t: Task) => {
    setEditing(t);
    setForm({
      employee_username: t.employee_username ?? "",
      employee_display:  t.resource_label ?? t.employee_username ?? "",
      title:             t.title,
      description:       t.description ?? "",
      due_date:          t.due_date ?? "",
      priority:          t.priority,
    });
    setModalErr(null);
    setShowModal(true);
  };

  // Met à jour l'employé sélectionné dans le formulaire (username + nom affiché)
  const handleEmpSelect = (username: string) => {
    const emp = employees.find(e => e.username === username);
    setForm(f => ({
      ...f,
      employee_username: username,
      employee_display: emp ? `${emp.first} ${emp.last}` : username,
    }));
  };

  // Crée (POST) ou met à jour (PATCH) une tâche via /tasks/manual/, selon l'état "editing"
  const saveTask = async () => {
    if (!form.title.trim() || !form.employee_username) return;
    setSaving(true); setModalErr(null);
    try {
      const body = {
        employee_username: form.employee_username,
        employee_display:  form.employee_display,
        title:             form.title.trim(),
        description:       form.description || undefined,
        due_date:          form.due_date || undefined,
        priority:          form.priority,
      };
      const r = await fetch(
        editing ? `${API_BASE}/tasks/manual/${editing.id}` : `${API_BASE}/tasks/manual/`,
        { method: editing ? "PATCH" : "POST", headers: { "Content-Type": "application/json", ...auth }, body: JSON.stringify(body) }
      );
      if (!r.ok) { const e = await r.json(); throw new Error(e.detail ?? `HTTP ${r.status}`); }
      setShowModal(false);
      await fetchTasks();
    } catch (e) { setModalErr(e instanceof Error ? e.message : "Erreur."); }
    finally { setSaving(false); }
  };

  // Déplace une tâche vers un nouveau statut (colonne Kanban), avec mise à jour optimiste locale
  const moveTask = async (id: number, status: string) => {
    try {
      await fetch(`${API_BASE}/tasks/manual/${id}`, { method: "PATCH", headers: { "Content-Type": "application/json", ...auth }, body: JSON.stringify({ status }) });
      setTasks(prev => prev.map(t => t.id === id ? { ...t, status: status as Task["status"] } : t));
    } catch { setError("Mise à jour impossible."); }
  };

  // Supprime définitivement une tâche après confirmation utilisateur
  const delTask = async (id: number) => {
    if (!confirm("Supprimer définitivement cette tâche ?")) return;
    try {
      await fetch(`${API_BASE}/tasks/manual/${id}`, { method: "DELETE", headers: auth });
      setTasks(prev => prev.filter(t => t.id !== id));
    } catch { setError("Suppression impossible."); }
  };

  // Applique les filtres (employé, priorité, recherche texte) à la liste des tâches pour l'affichage
  const visible = tasks.filter(t => {
    if (filterEmp  && t.employee_username !== filterEmp) return false;
    if (filterPrio && t.priority          !== filterPrio) return false;
    if (search && !t.title.toLowerCase().includes(search.toLowerCase())
      && !(t.resource_label ?? "").toLowerCase().includes(search.toLowerCase())) return false;
    return true;
  });

  // Calcule les indicateurs KPI affichés en haut du panneau (totaux par statut, retards, taux de complétion)
  const stats = {
    total:      tasks.length,
    todo:       tasks.filter(t => t.status === "todo").length,
    inProgress: tasks.filter(t => t.status === "in_progress").length,
    done:       tasks.filter(t => t.status === "done").length,
    overdue:    tasks.filter(t => isOverdue(t.due_date, t.status)).length,
  };
  const pct = stats.total > 0 ? Math.round((stats.done / stats.total) * 100) : 0;

  // Regroupe les employés par équipe pour l'affichage en <optgroup> dans les listes déroulantes
  const byTeam = React.useMemo(() => {
    const map = new Map<string, AiEmployee[]>();
    for (const e of employees) {
      const arr = map.get(e.team) ?? [];
      arr.push(e);
      map.set(e.team, arr);
    }
    return map;
  }, [employees]);

  return (
    <div className="task-panel">

      {/* ── Header ── */}
      <div className="tp-header">
        <div>
          <h2 className="tp-header__title">Tâches Assignées</h2>
          <p className="tp-header__sub">Créez, assignez et suivez les tâches de votre équipe ({employees.length} employés disponibles)</p>
        </div>
        <button className="btn-primary" onClick={openCreate}>+ Nouvelle tâche</button>
      </div>

      {/* ── KPI stats row ── */}
      <div className="tp-stats">
        <div className="tp-stat">
          <div className="tp-stat__val">{stats.total}</div>
          <div className="tp-stat__lbl">Total tâches</div>
        </div>
        <div className="tp-stat" style={{ borderLeftColor: "#64748b" }}>
          <div className="tp-stat__val" style={{ color: "#64748b" }}>{stats.todo}</div>
          <div className="tp-stat__lbl">À faire</div>
        </div>
        <div className="tp-stat" style={{ borderLeftColor: "#2563eb" }}>
          <div className="tp-stat__val" style={{ color: "#2563eb" }}>{stats.inProgress}</div>
          <div className="tp-stat__lbl">En cours</div>
        </div>
        <div className="tp-stat" style={{ borderLeftColor: "#059669" }}>
          <div className="tp-stat__val" style={{ color: "#059669" }}>{stats.done}</div>
          <div className="tp-stat__lbl">Terminées</div>
        </div>
        {stats.overdue > 0 && (
          <div className="tp-stat" style={{ borderLeftColor: "#dc2626" }}>
            <div className="tp-stat__val" style={{ color: "#dc2626" }}>{stats.overdue}</div>
            <div className="tp-stat__lbl">En retard</div>
          </div>
        )}
        <div className="tp-stat tp-stat--pct">
          <div className="tp-stat__val">{pct}%</div>
          <div className="tp-stat__lbl">Taux de complétion</div>
          <div className="tp-stat__progress">
            <div className="tp-stat__progress-fill" style={{ width: `${pct}%` }} />
          </div>
        </div>
      </div>

      {/* ── Filters ── */}
      <div className="tp-filters">
        <div className="tp-search-wrap">
          <span className="tp-search-icon"><IconSearch size={14} /></span>
          <input
            className="tp-search"
            placeholder="Rechercher une tâche ou un employé…"
            value={search}
            onChange={e => setSearch(e.target.value)}
          />
        </div>
        <select className="tp-filter-sel" value={filterEmp} onChange={e => setFilterEmp(e.target.value)}>
          <option value="">Tous les employés</option>
          {Array.from(byTeam.entries()).map(([team, emps]) => (
            <optgroup key={team} label={team}>
              {emps.map(e => <option key={e.username} value={e.username}>{e.first} {e.last}</option>)}
            </optgroup>
          ))}
        </select>
        <select className="tp-filter-sel" value={filterPrio} onChange={e => setFilterPrio(e.target.value)}>
          <option value="">Toutes priorités</option>
          <option value="urgent">Urgente</option>
          <option value="high">Haute</option>
          <option value="medium">Moyenne</option>
          <option value="low">Basse</option>
        </select>
        <button className="refresh-btn" onClick={() => void fetchTasks()} disabled={loading}>
          {loading ? "Chargement…" : "Actualiser"}
        </button>
      </div>

      {error && <div className="error" style={{ marginBottom: "1rem" }}>{error} <button className="btn-ghost" style={{ marginLeft: 8, padding: "2px 8px" }} onClick={() => setError(null)}>×</button></div>}

      {/* ── Kanban board ── */}
      <div className="kanban-board">
        {COLUMNS.map(col => {
          const colTasks = visible.filter(t => t.status === col.key);
          return (
            <div key={col.key} className="kanban-col">
              <div className="kanban-col__head" style={{ borderTopColor: col.color }}>
                <span style={{ color: col.color, fontSize: "1rem" }}>{col.icon}</span>
                <span className="kanban-col__title" style={{ color: col.color }}>{col.label}</span>
                <span className="kanban-col__badge" style={{ background: col.color + "18", color: col.color, border: `1px solid ${col.color}33` }}>{colTasks.length}</span>
              </div>

              <div className="kanban-col__body">
                {colTasks.length === 0 && <div className="kanban-empty">Aucune tâche</div>}

                {colTasks.map(task => {
                  const pm = PRIORITY_META[task.priority] ?? PRIORITY_META.medium;
                  const overdue = isOverdue(task.due_date, task.status);
                  const soon    = isDueSoon(task.due_date, task.status);
                  return (
                    <div key={task.id} className={`tcard${overdue ? " tcard--overdue" : ""}`}>
                      <div className="tcard__top">
                        <span className="tcard__prio" style={{ color: pm.color, background: pm.bg, border: `1px solid ${pm.color}33` }}>
                          {pm.icon} {pm.label}
                        </span>
                        <div className="tcard__actions">
                          <button className="tcard__btn" onClick={() => openEdit(task)} title="Modifier"><IconEdit size={13} /></button>
                          <button className="tcard__btn tcard__btn--del" onClick={() => delTask(task.id)} title="Supprimer"><IconClose size={13} /></button>
                        </div>
                      </div>

                      <div className="tcard__title">{task.title}</div>
                      {task.description && <div className="tcard__desc">{task.description}</div>}

                      <div className="tcard__meta">
                        <span className="tcard__emp">
                          <span className="tcard__avatar">{(task.resource_label ?? task.employee_username ?? "?")[0].toUpperCase()}</span>
                          {task.resource_label ?? task.employee_username ?? `#${task.id}`}
                        </span>
                        {task.due_date && (
                          <span className="tcard__due" style={{ color: overdue ? "#dc2626" : soon ? "#d97706" : "#94a3b8", display: "inline-flex", alignItems: "center", gap: "0.25rem" }}>
                            {overdue ? <><IconWarning size={11} /> Retard —</> : soon ? <IconClock size={11} /> : null}
                            {fmtDate(task.due_date)}
                          </span>
                        )}
                      </div>

                      <div className="tcard__moves">
                        {col.key === "todo" && (
                          <button className="tmove-btn tmove-btn--fwd" onClick={() => moveTask(task.id, "in_progress")}>Démarrer <IconArrowRight size={12} /></button>
                        )}
                        {col.key === "in_progress" && (
                          <>
                            <button className="tmove-btn" onClick={() => moveTask(task.id, "todo")}><IconBack size={12} /> Retour</button>
                            <button className="tmove-btn tmove-btn--fwd" onClick={() => moveTask(task.id, "done")}>Terminer <IconCheck size={12} /></button>
                          </>
                        )}
                        {col.key === "done" && (
                          <button className="tmove-btn" onClick={() => moveTask(task.id, "in_progress")}><IconBack size={12} /> Réouvrir</button>
                        )}
                        {col.key !== "cancelled" && col.key !== "done" && (
                          <button className="tmove-btn tmove-btn--cancel" onClick={() => moveTask(task.id, "cancelled")}>Annuler</button>
                        )}
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          );
        })}
      </div>

      {/* ── Modal create/edit ── */}
      {showModal && (
        <div className="modal-overlay" onClick={() => setShowModal(false)}>
          <div className="modal-box" onClick={e => e.stopPropagation()}>
            <div className="modal-box__head">
              <h3>{editing ? "Modifier la tâche" : "Assigner une nouvelle tâche"}</h3>
              <button className="modal-close" onClick={() => setShowModal(false)}>×</button>
            </div>
            <div className="modal-box__body">
              <label className="field">
                <span>Employé concerné *</span>
                <select
                  value={form.employee_username}
                  onChange={e => handleEmpSelect(e.target.value)}
                >
                  {Array.from(byTeam.entries()).map(([team, emps]) => (
                    <optgroup key={team} label={`── ${team} ──`}>
                      {emps.map(e => (
                        <option key={e.username} value={e.username}>
                          {e.first} {e.last}{e.is_lead === "True" ? " ★" : ""}
                        </option>
                      ))}
                    </optgroup>
                  ))}
                </select>
              </label>
              <label className="field">
                <span>Titre de la tâche *</span>
                <input
                  value={form.title}
                  onChange={e => setForm(f => ({ ...f, title: e.target.value }))}
                  placeholder="Ex. : Revue du backlog sprint, Mise à jour documentation API…"
                />
              </label>
              <div style={{ display: "flex", gap: "1rem" }}>
                <label className="field" style={{ flex: 1 }}>
                  <span>Priorité</span>
                  <select value={form.priority} onChange={e => setForm(f => ({ ...f, priority: e.target.value as Task["priority"] }))}>
                    <option value="low">↓ Basse</option>
                    <option value="medium">→ Moyenne</option>
                    <option value="high">↑ Haute</option>
                    <option value="urgent">‼ Urgente</option>
                  </select>
                </label>
                <label className="field" style={{ flex: 1 }}>
                  <span>Échéance</span>
                  <input type="date" value={form.due_date} min={today} onChange={e => setForm(f => ({ ...f, due_date: e.target.value }))} />
                </label>
              </div>
              <label className="field">
                <span>Description (optionnel)</span>
                <textarea
                  rows={3}
                  value={form.description}
                  onChange={e => setForm(f => ({ ...f, description: e.target.value }))}
                  placeholder="Contexte, objectifs, ressources nécessaires, critères d'acceptation…"
                />
              </label>
              {modalErr && <div className="error">{modalErr}</div>}
            </div>
            <div className="modal-box__foot">
              <button className="btn-ghost" onClick={() => setShowModal(false)}>Annuler</button>
              <button className="btn-primary" onClick={saveTask} disabled={saving || !form.title.trim() || !form.employee_username}>
                {saving ? "Enregistrement…" : editing ? "Enregistrer les modifications" : "Créer et assigner"}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
