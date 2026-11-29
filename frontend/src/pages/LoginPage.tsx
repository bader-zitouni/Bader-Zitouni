import React from "react";

const API_BASE = (import.meta as any).env?.VITE_API_BASE_URL ?? "http://127.0.0.1:8000";

export type AuthUser = {
  sub: string;   // email
  name: string;
  avatar: string;
  role: string;
};

type Props = { onLogin: (user: AuthUser, token: string) => void };

// Doit rester aligné avec ALLOWED_MANAGER_EMAIL côté backend (routers/auth.py).
// La validation ci-dessous est un confort utilisateur : le serveur revérifie tout.
const ALLOWED_EMAIL = "tguermazi@vermeg.com";
const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

/**
 * Page de connexion : formulaire email uniquement (accès restreint au manager
 * autorisé). Appelle POST /auth/login du backend puis délègue le résultat
 * au parent via la prop onLogin (voir App.tsx qui bascule vers DashboardLayout).
 */
export const LoginPage: React.FC<Props> = ({ onLogin }) => {
  const [email, setEmail] = React.useState("");
  const [touched, setTouched] = React.useState(false);
  const [loading, setLoading] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);

  // Validation côté client (confort UX) : format email + email autorisé.
  // Le backend revalide systématiquement, cette fonction ne fait qu'anticiper.
  const validate = (value: string): string | null => {
    const v = value.trim().toLowerCase();
    if (!v) return "L'adresse email est obligatoire.";
    if (!EMAIL_RE.test(v)) return "Format d'adresse email invalide.";
    if (v !== ALLOWED_EMAIL) return "Accès refusé : vous n'avez pas le droit de vous connecter.";
    return null;
  };

  const validationError = validate(email);
  const showInlineError = touched && validationError !== null;

  // Soumet l'email au backend (/auth/login), stocke le JWT reçu et notifie
  // le parent (App.tsx) via onLogin pour terminer l'authentification.
  const handleLogin = async () => {
    setTouched(true);
    if (validationError) {
      setError(validationError);
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const res = await fetch(`${API_BASE}/auth/login`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email: email.trim().toLowerCase() }),
      });
      if (!res.ok) {
        const payload = await res.json().catch(() => null);
        throw new Error(payload?.detail ?? "Échec de la connexion.");
      }
      const data = await res.json();
      localStorage.setItem("auth_token", data.token);
      onLogin(
        {
          sub: data.user.email,
          name: data.user.name,
          avatar: data.user.avatar_url ?? "",
          role: data.user.role,
        },
        data.token
      );
    } catch (e: any) {
      setError(e?.message ?? "Connexion impossible — vérifiez que le backend est démarré.");
    } finally {
      setLoading(false);
    }
  };

  const [shake, setShake] = React.useState(false);
  const [focused, setFocused] = React.useState(false);

  React.useEffect(() => {
    if (error && !showInlineError) {
      setShake(true);
      const t = setTimeout(() => setShake(false), 500);
      return () => clearTimeout(t);
    }
  }, [error, showInlineError]);

  const now = new Date();
  const dateLabel = now.toLocaleDateString("fr-FR", { weekday: "long", day: "numeric", month: "long", year: "numeric" });

  return (
    <div className="login-shell">
      <div className="login-shell__bg" aria-hidden="true">
        <div className="login-orb login-orb--1" />
        <div className="login-orb login-orb--2" />
        <div className="login-grid" />
      </div>

      <div className="login-wrap">
        {/* ── Panneau gauche : identité produit ─────────────────────── */}
        <div className="login-showcase">
          <div className="login-showcase__top">
            <div className="vermeg-logo vermeg-logo--light">
              <span className="vermeg-slash">/</span>
              <span className="vermeg-name">vermeg</span>
            </div>
            <span className="login-showcase__badge">Plateforme interne</span>
          </div>

          <div className="login-showcase__hero">
            <h1 className="login-showcase__title">
              Assistant de Pilotage<br />de la Charge
            </h1>
            <p className="login-showcase__desc">
              Vision unifiée de l'activité ingénierie : Jira, GitLab et Outlook agrégés
              en temps réel pour piloter la charge de vos équipes.
            </p>
          </div>

          <div className="login-showcase__features">
            <div className="login-feature">
              <span className="login-feature__icon login-feature__icon--jira">◆</span>
              <div>
                <div className="login-feature__title">Suivi Jira</div>
                <div className="login-feature__sub">Tickets & sprints en direct</div>
              </div>
            </div>
            <div className="login-feature">
              <span className="login-feature__icon login-feature__icon--gitlab">◆</span>
              <div>
                <div className="login-feature__title">Activité GitLab</div>
                <div className="login-feature__sub">Commits, MRs, revues</div>
              </div>
            </div>
            <div className="login-feature">
              <span className="login-feature__icon login-feature__icon--outlook">◆</span>
              <div>
                <div className="login-feature__title">Agenda Outlook</div>
                <div className="login-feature__sub">Réunions & disponibilité</div>
              </div>
            </div>
            <div className="login-feature">
              <span className="login-feature__icon login-feature__icon--ai">◆</span>
              <div>
                <div className="login-feature__title">Analyse IA</div>
                <div className="login-feature__sub">Détection de surcharge</div>
              </div>
            </div>
          </div>

          <div className="login-showcase__footer">
            <span className="login-live-dot" />
            <span>Synchronisation active</span>
            <span className="login-showcase__sep">·</span>
            <span className="login-showcase__date">{dateLabel}</span>
          </div>
        </div>

        {/* ── Panneau droit : formulaire ─────────────────────────────── */}
        <div className={`login-card${shake ? " login-card--shake" : ""}`}>
          <div className="login-card__inner">
            <div className="login-logos login-logos--mobile">
              <div className="vermeg-logo">
                <span className="vermeg-slash">/</span>
                <span className="vermeg-name">vermeg</span>
              </div>
            </div>

            <div className="login-card__head">
              <h2 className="login-title">Connexion Manager</h2>
              <p className="login-sub">Accédez à votre tableau de bord de pilotage</p>
            </div>

            <div className="login-form">
              <label className="login-label" htmlFor="login-email">Adresse email professionnelle</label>
              <div className={`login-input-wrap${focused ? " login-input-wrap--focus" : ""}${showInlineError ? " login-input-wrap--invalid" : ""}`}>
                <svg className="login-input-icon" width="16" height="16" viewBox="0 0 24 24" fill="none" aria-hidden="true">
                  <path d="M3 6.5C3 5.67 3.67 5 4.5 5h15c.83 0 1.5.67 1.5 1.5v11c0 .83-.67 1.5-1.5 1.5h-15A1.5 1.5 0 013 17.5v-11z" stroke="currentColor" strokeWidth="1.6"/>
                  <path d="M4 6.5l8 6.2 8-6.2" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round"/>
                </svg>
                <input
                  id="login-email"
                  className="login-input"
                  value={email}
                  onChange={(e) => { setEmail(e.target.value); setError(null); }}
                  onFocus={() => setFocused(true)}
                  onBlur={() => { setTouched(true); setFocused(false); }}
                  onKeyDown={(e) => e.key === "Enter" && handleLogin()}
                  placeholder="prenom.nom@vermeg.com"
                  type="email"
                  autoComplete="email"
                  autoFocus
                  aria-invalid={showInlineError}
                  aria-describedby={showInlineError ? "login-email-error" : undefined}
                />
              </div>
              {showInlineError && (
                <p id="login-email-error" className="login-field-error">
                  <svg width="13" height="13" viewBox="0 0 24 24" fill="none" aria-hidden="true">
                    <circle cx="12" cy="12" r="9" stroke="currentColor" strokeWidth="1.8"/>
                    <path d="M12 8v5" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round"/>
                    <circle cx="12" cy="16" r="1" fill="currentColor"/>
                  </svg>
                  {validationError}
                </p>
              )}

              <button
                className="login-submit-btn"
                onClick={handleLogin}
                disabled={loading || email.trim().length === 0}
              >
                {loading ? (
                  <span className="login-submit-btn__loading">
                    <span className="login-spinner" />
                    Connexion en cours…
                  </span>
                ) : (
                  <span className="login-submit-btn__idle">
                    Se connecter
                    <svg width="15" height="15" viewBox="0 0 24 24" fill="none" aria-hidden="true">
                      <path d="M5 12h14M13 6l6 6-6 6" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"/>
                    </svg>
                  </span>
                )}
              </button>
            </div>

            {error && !showInlineError && (
              <p className="login-error">
                <svg width="15" height="15" viewBox="0 0 24 24" fill="none" aria-hidden="true">
                  <circle cx="12" cy="12" r="9" stroke="currentColor" strokeWidth="1.8"/>
                  <path d="M12 8v5" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round"/>
                  <circle cx="12" cy="16" r="1" fill="currentColor"/>
                </svg>
                {error}
              </p>
            )}

            <div className="login-security-note">
              <svg width="13" height="13" viewBox="0 0 24 24" fill="none" aria-hidden="true">
                <path d="M12 2l7 3.5v5c0 5-3 8.5-7 11-4-2.5-7-6-7-11v-5L12 2z" stroke="currentColor" strokeWidth="1.5" strokeLinejoin="round"/>
              </svg>
              Accès réservé au manager autorisé
            </div>

            <p className="login-footer">Vermeg © 2026 · Tous droits réservés</p>
          </div>
        </div>
      </div>
    </div>
  );
};
