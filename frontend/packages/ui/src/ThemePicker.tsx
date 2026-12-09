import { useEffect, useState } from "react";

type Theme = "system" | "light" | "dark";
type Labels = Record<Theme, string> & { theme: string };

function readTheme(): Theme {
  const saved = localStorage.getItem("sansar-theme");
  return saved === "light" || saved === "dark" ? saved : "system";
}

export function ThemePicker({ labels, className }: { labels: Labels; className?: string }) {
  const [theme, setTheme] = useState<Theme>(readTheme);
  useEffect(() => {
    const preference = window.matchMedia("(prefers-color-scheme: dark)");
    const sync = () => {
      document.documentElement.dataset.theme = theme === "system"
        ? (preference.matches ? "dark" : "light")
        : theme;
    };
    sync();
    if (theme === "system") preference.addEventListener("change", sync);
    return () => preference.removeEventListener("change", sync);
  }, [theme]);
  return <select aria-label={labels.theme} className={className} value={theme} onChange={(event) => {
    const next = event.currentTarget.value as Theme;
    localStorage.setItem("sansar-theme", next);
    setTheme(next);
  }}>
    <option value="system">{labels.system}</option>
    <option value="light">{labels.light}</option>
    <option value="dark">{labels.dark}</option>
  </select>;
}
