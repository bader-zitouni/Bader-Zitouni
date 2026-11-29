import React from "react";
import ReactDOM from "react-dom/client";
import { App } from "./pages/App";
import "./styles.css";

// Point d'entrée de l'application React : monte le composant racine App
// dans le noeud DOM #root (voir index.html). Le rendu se fait dans le
// composant App défini dans pages/App.tsx.
ReactDOM.createRoot(document.getElementById("root") as HTMLElement).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>,
);
