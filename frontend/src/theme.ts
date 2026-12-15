import { useEffect, useState, useSyncExternalStore } from "react";

export type ThemePreference = "system" | "dark" | "light";
const KEY = "dw-theme";
const listeners = new Set<() => void>();

function read(): ThemePreference {
  try { const v = localStorage.getItem(KEY); return v === "light" || v === "system" ? v : "dark"; } catch { return "dark"; }
}
export function setThemePreference(preference: ThemePreference) {
  try { localStorage.setItem(KEY, preference); } catch { /* storage unavailable: the choice lasts until reload */ }
  listeners.forEach((l) => l());
}
function subscribe(callback: () => void) {
  listeners.add(callback);
  window.addEventListener("storage", callback);
  return () => { listeners.delete(callback); window.removeEventListener("storage", callback); };
}
const darkQuery = () => (typeof window.matchMedia === "function" ? window.matchMedia("(prefers-color-scheme: dark)") : null);

/** The saved choice (system, dark or light) and what it resolves to right now. Shared by every component. */
export function useTheme() {
  const preference = useSyncExternalStore(subscribe, read, () => "dark" as ThemePreference);
  const [systemDark, setSystemDark] = useState(() => darkQuery()?.matches ?? true);
  useEffect(() => {
    const query = darkQuery();
    if (!query?.addEventListener) return;
    const onChange = () => setSystemDark(query.matches);
    query.addEventListener("change", onChange);
    return () => query.removeEventListener("change", onChange);
  }, []);
  const resolved: "dark" | "light" = preference === "system" ? (systemDark ? "dark" : "light") : preference;
  return { preference, resolved, setPreference: setThemePreference };
}
