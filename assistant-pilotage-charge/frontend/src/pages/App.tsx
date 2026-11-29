import React from "react";
import { DashboardLayout } from "../ui/DashboardLayout";
import { LoginPage, AuthUser } from "./LoginPage";

const API_BASE = (import.meta as any).env?.VITE_API_BASE_URL ?? "http://127.0.0.1:8000";

/**
 * Composant racine : gère l'état d'authentification global et bascule entre
 * LoginPage (non connecté) et DashboardLayout (connecté). Au montage, tente
 * de restaurer la session via le JWT stocké en localStorage en appelant
 * GET /auth/me du backend.
 */
export const App: React.FC = () => {
  const [user, setUser] = React.useState<AuthUser | null>(null);
  const [token, setToken] = React.useState<string | null>(null);
  const [checking, setChecking] = React.useState(true);

  // Vérifie au chargement si un token valide existe déjà (reprise de session).
  React.useEffect(() => {
    // Reprise de session : le seul point d'entrée est le JWT stocké localement.
    // (L'ancien passage de token via ?token= servait aux redirections OAuth,
    // supprimées avec Google/Apple.)
    const saved = localStorage.getItem("auth_token");
    if (!saved) {
      setChecking(false);
      return;
    }

    fetch(`${API_BASE}/auth/me`, { headers: { Authorization: `Bearer ${saved}` } })
      .then((r) => {
        if (!r.ok) throw new Error("invalid");
        return r.json();
      })
      .then((data) => {
        setUser({ sub: data.sub, name: data.name, avatar: data.avatar ?? "", role: data.role });
        setToken(saved);
      })
      .catch(() => localStorage.removeItem("auth_token"))
      .finally(() => setChecking(false));
  }, []);

  // Callback passé à LoginPage : appelé après une connexion réussie.
  const handleLogin = (u: AuthUser, t: string) => {
    setUser(u);
    setToken(t);
  };

  // Déconnexion : purge le token local et réinitialise l'état auth.
  const handleLogout = () => {
    localStorage.removeItem("auth_token");
    setUser(null);
    setToken(null);
  };

  if (checking) {
    return (
      <div className="auth-loading">
        <div className="auth-spinner" />
      </div>
    );
  }

  if (!user || !token) {
    return <LoginPage onLogin={handleLogin} />;
  }

  return <DashboardLayout user={user} token={token} onLogout={handleLogout} />;
};
