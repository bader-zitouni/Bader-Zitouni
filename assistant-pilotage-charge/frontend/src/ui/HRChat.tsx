import React from "react";
import {
  IconAlert, IconTrophy, IconWarning, IconChart, IconTeam, IconTarget,
  IconCommit, IconFire, IconTrend, IconIdea, IconTask, IconAI, IconUser,
  IconTrash, IconSend, IconHourglass,
} from "./Icons";

const API_BASE = (import.meta as any).env?.VITE_API_BASE_URL ?? "http://127.0.0.1:8000";

// ── Types ──────────────────────────────────────────────────────────────────────

type Message = {
  id: number;
  role: "user" | "assistant";
  content: string;
  loading?: boolean;
};

// ── Quick-action chips ────────────────────────────────────────────────────────

const QUICK_ACTIONS = [
  { Icon: IconAlert,   label: "Surchargés",        q: "Qui sont les employés surchargés ce mois-ci ? Donne les détails et les risques." },
  { Icon: IconTrophy,  label: "Meilleurs profils",    q: "Quels sont les 10 meilleurs employés les plus productifs ce mois ? Classe-les avec leurs scores." },
  { Icon: IconWarning, label: "Risques burnout",   q: "Quels employés sont à risque de burnout ce mois ? Analyse en détail et recommande des actions urgentes." },
  { Icon: IconChart,   label: "Vue globale",       q: "Donne-moi une synthèse complète de l'état de charge de toute l'entreprise ce mois-ci." },
  { Icon: IconTeam,    label: "Équipe Backend",    q: "Analyse en détail la charge de travail et les performances de l'équipe backend." },
  { Icon: IconTarget,  label: "Équipe QA",         q: "Quel est l'état de charge et la performance de l'équipe QA ce mois ?" },
  { Icon: IconCommit,  label: "Équipe Frontend",   q: "Analyse la charge de travail de l'équipe frontend. Y a-t-il des déséquilibres ?" },
  { Icon: IconFire,    label: "Équipe DevOps",     q: "Comment se porte l'équipe DevOps ce mois-ci ? Qui est le plus sollicité ?" },
  { Icon: IconTrend,   label: "Sous-actifs",       q: "Quels employés ont une activité faible ce mois ? Analyse les causes possibles." },
  { Icon: IconIdea,    label: "Data Engineering",  q: "Analyse l'équipe data-engineering : charge, performances et recommandations." },
  { Icon: IconTask,    label: "Rapport mensuel",   q: "Génère un rapport mensuel complet RH avec les points clés, alertes et recommandations stratégiques." },
  { Icon: IconChart,   label: "Déséquilibres",     q: "Y a-t-il des déséquilibres de charge entre les équipes ? Quelles redistributions recommandes-tu ?" },
];

const MONTHS = [
  { value: "2025-10", label: "Octobre 2025" },
  { value: "2025-09", label: "Septembre 2025" },
  { value: "2025-08", label: "Août 2025" },
  { value: "2025-07", label: "Juillet 2025" },
  { value: "2025-06", label: "Juin 2025" },
];

// ── Markdown renderer (minimal) ───────────────────────────────────────────────

// Convertit un texte markdown minimal (titres ##/###, listes, **gras**)
// en éléments React, sans dépendance externe.
function renderMarkdown(text: string): React.ReactNode {
  const lines = text.split("\n");
  return lines.map((line, i) => {
    if (line.startsWith("## ")) return <h3 key={i} className="chat-md-h2">{line.slice(3)}</h3>;
    if (line.startsWith("### ")) return <h4 key={i} className="chat-md-h3">{line.slice(4)}</h4>;
    if (line.startsWith("- ") || line.startsWith("* ")) {
      // Bold **text**
      const content = line.slice(2).replace(/\*\*(.+?)\*\*/g, "§§$1§§");
      const parts = content.split("§§");
      return (
        <div key={i} className="chat-md-li">
          <span className="chat-md-bullet">•</span>
          <span>{parts.map((p, j) => j % 2 === 1 ? <strong key={j}>{p}</strong> : p)}</span>
        </div>
      );
    }
    if (line.trim() === "") return <div key={i} style={{ height: "0.4rem" }} />;
    // Inline bold
    const content = line.replace(/\*\*(.+?)\*\*/g, "§§$1§§");
    const parts = content.split("§§");
    return (
      <p key={i} className="chat-md-p">
        {parts.map((p, j) => j % 2 === 1 ? <strong key={j}>{p}</strong> : p)}
      </p>
    );
  });
}

// ── Typing indicator ─────────────────────────────────────────────────────────

// Indicateur visuel "en train d'écrire" affiché pendant le streaming de la réponse IA.
const TypingDots: React.FC = () => (
  <div className="chat-typing">
    <span /><span /><span />
  </div>
);

// ── HRChat ────────────────────────────────────────────────────────────────────

/**
 * Chat IA "ARIA" : interface conversationnelle RH avec streaming de réponse.
 * Envoie les questions à POST /ai/chat du backend (réponse en flux/stream
 * lue via ReadableStream) avec l'historique et le mois sélectionné en contexte.
 * Utilisé dans DashboardLayout.tsx (onglet Chat IA).
 */
export const HRChat: React.FC<{ token: string }> = () => {
  const [messages, setMessages] = React.useState<Message[]>([
    {
      id: 0,
      role: "assistant",
      content:
        "## Bonjour, je suis ARIA\n\nJe suis votre **Assistant RH IA** intégré dans la plateforme d'intelligence des effectifs de Vermeg.\n\nJ'analyse en temps réel les données de vos **200 employés** depuis trois sources :\n- **Jira** — tâches, tickets, priorités\n- **GitLab** — commits, activité développement\n- **Outlook** — réunions, charge meeting\n\nPosez-moi des questions comme :\n- *\"Qui risque le burnout ce mois ?\"*\n- *\"Analyse l'équipe backend en détail\"*\n- *\"Compare Pierre et Ahmed\"*\n- *\"Génère un rapport mensuel complet\"*\n\nUtilisez les **chips de questions rapides** ci-dessus pour commencer.",
    },
  ]);
  const [input, setInput] = React.useState("");
  const [month, setMonth] = React.useState("2025-10");
  const [loading, setLoading] = React.useState(false);
  const nextId = React.useRef(1);
  const bottomRef = React.useRef<HTMLDivElement>(null);
  const inputRef = React.useRef<HTMLTextAreaElement>(null);

  // Auto-scroll
  React.useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  // Envoie la question au backend (/ai/chat) et affiche la réponse IA au fur
  // et à mesure de sa réception (streaming), avec l'historique de conversation.
  const sendQuestion = async (question: string) => {
    if (!question.trim() || loading) return;

    const userMsg: Message = { id: nextId.current++, role: "user", content: question };
    const assistantId = nextId.current++;
    const assistantMsg: Message = { id: assistantId, role: "assistant", content: "", loading: true };

    setMessages(prev => [...prev, userMsg, assistantMsg]);
    setInput("");
    setLoading(true);

    // Build history (exclude the placeholder we just added)
    const history = messages
      .filter(m => !m.loading)
      .map(m => ({ role: m.role, content: m.content }));

    try {
      const res = await fetch(`${API_BASE}/ai/chat`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question, month, history }),
      });

      if (!res.ok || !res.body) {
        throw new Error(`HTTP ${res.status}`);
      }

      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let full = "";

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        full += decoder.decode(value, { stream: true });
        setMessages(prev =>
          prev.map(m => m.id === assistantId ? { ...m, content: full, loading: false } : m)
        );
      }
    } catch (err: any) {
      setMessages(prev =>
        prev.map(m =>
          m.id === assistantId
            ? { ...m, content: `**Erreur** : ${err.message}. Vérifiez qu'Ollama est démarré.`, loading: false }
            : m
        )
      );
    } finally {
      setLoading(false);
    }
  };

  // Envoie le message sur Entrée (Shift+Entrée conserve le saut de ligne).
  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      void sendQuestion(input);
    }
  };

  // Réinitialise la conversation à son état initial.
  const clearChat = () => {
    setMessages([{
      id: nextId.current++,
      role: "assistant",
      content: "Conversation réinitialisée. Comment puis-je vous aider ?",
    }]);
  };

  return (
    <div className="hrchat">

      {/* ── Header ── */}
      <div className="hrchat__header">
        <div className="hrchat__header-left">
          <div className="hrchat__avatar-icon"><IconAI size={20} /></div>
          <div>
            <div className="hrchat__title">ARIA — Assistant RH IA</div>
            <div className="hrchat__subtitle">llama3.2:3b · Données réelles CSV · RAG simplifié · 200 employés</div>
          </div>
        </div>
        <div className="hrchat__header-right">
          <div className="hrchat__month-select">
            <label className="hrchat__month-label">Période analysée</label>
            <select className="v-select" value={month} onChange={e => setMonth(e.target.value)}>
              {MONTHS.map(m => <option key={m.value} value={m.value}>{m.label}</option>)}
            </select>
          </div>
          <button className="hrchat__clear-btn" onClick={clearChat} title="Réinitialiser">
            <IconTrash size={13} /> Effacer
          </button>
        </div>
      </div>

      {/* ── Quick actions ── */}
      <div className="hrchat__chips">
        <span className="hrchat__chips-label">Questions rapides :</span>
        <div className="hrchat__chips-list">
          {QUICK_ACTIONS.map(a => (
            <button
              key={a.label}
              className="hrchat__chip"
              onClick={() => void sendQuestion(a.q)}
              disabled={loading}
            >
              <a.Icon size={13} /> {a.label}
            </button>
          ))}
        </div>
      </div>

      {/* ── Messages ── */}
      <div className="hrchat__messages">
        {messages.map(msg => (
          <div key={msg.id} className={`chat-msg chat-msg--${msg.role}`}>
            <div className={`chat-msg__avatar chat-msg__avatar--${msg.role}`}>
              {msg.role === "assistant" ? <IconAI size={16} /> : <IconUser size={16} />}
            </div>
            <div className={`chat-msg__bubble chat-msg__bubble--${msg.role}`}>
              {msg.loading
                ? <TypingDots />
                : msg.role === "assistant"
                  ? <div className="chat-md">{renderMarkdown(msg.content)}</div>
                  : <span>{msg.content}</span>
              }
            </div>
          </div>
        ))}
        <div ref={bottomRef} />
      </div>

      {/* ── Input ── */}
      <div className="hrchat__input-area">
        <div className="hrchat__input-wrap">
          <textarea
            ref={inputRef}
            className="hrchat__input"
            placeholder="Posez votre question RH… (Entrée pour envoyer, Shift+Entrée pour nouvelle ligne)"
            value={input}
            onChange={e => setInput(e.target.value)}
            onKeyDown={handleKeyDown}
            rows={2}
            disabled={loading}
          />
          <button
            className={`hrchat__send${loading ? " hrchat__send--loading" : ""}`}
            onClick={() => void sendQuestion(input)}
            disabled={loading || !input.trim()}
          >
            {loading ? <IconHourglass size={16} /> : <IconSend size={16} />}
          </button>
        </div>
        <div className="hrchat__input-hint">
          Entrée pour envoyer · Shift+Entrée pour saut de ligne · Les données sont basées sur {month}
        </div>
      </div>

    </div>
  );
};
