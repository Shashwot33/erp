import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

import App from "./App";
import { initializeLanguage } from "./i18n";
import "./styles.css";

async function start(): Promise<void> {
  await initializeLanguage();
  const root = document.getElementById("root");
  if (!root) throw new Error("Missing application root");
  createRoot(root).render(
    <StrictMode>
      <App />
    </StrictMode>,
  );
}

void start();
