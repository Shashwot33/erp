import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

import App from "./App";
import { FamilyWorkspace } from "./FamilyWorkspace";
import { initializeLanguage } from "./i18n";
import "./styles.css";

async function start(): Promise<void> {
  const family = /^\/family(?:\/|$)/.test(location.pathname);
  if (!family) await initializeLanguage();
  const root = document.getElementById("root");
  if (!root) throw new Error("Missing application root");
  createRoot(root).render(
    <StrictMode>
      {family ? <FamilyWorkspace /> : <App />}
    </StrictMode>,
  );
}

void start();
