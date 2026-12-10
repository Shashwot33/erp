import { useSyncExternalStore } from "react";

import type { SchoolPage } from "./School";

export type Screen = "people" | "school" | "pilotTools" | "assistant" | "demoProfile" | "canteenPos";

const segments: Record<Screen, string> = {
  school: "school",
  people: "people",
  pilotTools: "pilot",
  assistant: "assistant",
  demoProfile: "profile",
  canteenPos: "canteen",
};

export function workspacePath(screen: Screen, detail?: string): string {
  const path = `/workspace/${segments[screen]}`;
  return detail ? `${path}/${detail.replace(/[A-Z]/g, (letter) => `-${letter.toLowerCase()}`).replaceAll("_", "-")}` : path;
}

function subscribe(listener: () => void) {
  window.addEventListener("popstate", listener);
  return () => window.removeEventListener("popstate", listener);
}

export function useWorkspacePath(): string {
  return useSyncExternalStore(subscribe, () => window.location.pathname);
}

export function navigateWorkspace(path: string, replace = false): void {
  if (window.location.pathname === path) return;
  if (replace) window.history.replaceState(null, "", path);
  else window.history.pushState(null, "", path);
  window.dispatchEvent(new PopStateEvent("popstate"));
}

export function resolveWorkspace(
  path: string,
  navigation: readonly Screen[],
  pages: readonly SchoolPage[],
  home: Screen,
  role?: string,
) {
  const screenPath = (screen: Screen, page?: SchoolPage) =>
    workspacePath(screen, screen === "school" ? page : screen === "demoProfile" ? role : undefined);
  const page = pages.find((item) => screenPath("school", item) === path);
  const requested = navigation.find((item) => screenPath(item) === path);
  const screen = page && navigation.includes("school") ? "school" : requested ?? home;
  const schoolPage = page ?? pages[0] ?? "students";
  return { screen, schoolPage, canonical: screenPath(screen, schoolPage) };
}
