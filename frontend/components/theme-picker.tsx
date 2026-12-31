"use client";

import { useEffect, useState } from "react";

type Theme = "system" | "light" | "dark";

export function ThemePicker() {
  const [theme, setTheme] = useState<Theme>("system");
  useEffect(() => {
    try {
      const saved = window.localStorage.getItem("executive-theme");
      if (saved === "light" || saved === "dark") {
        document.documentElement.dataset.theme = saved;
        // Read the browser preference after hydration.
        queueMicrotask(() => setTheme(saved));
      }
    } catch {
      // Session preferences still work when device storage is unavailable.
    }
  }, []);

  function change(value: Theme) {
    document.documentElement.dataset.theme = value;
    setTheme(value);
    try { window.localStorage.setItem("executive-theme", value); } catch {}
  }

  return (
    <label className="flex items-center justify-end gap-2 px-4 py-2 text-sm text-muted-foreground sm:px-8">
      Theme
      <select className="rounded-md border border-border bg-card px-2 py-1 text-card-foreground"
        value={theme} onChange={(event) => change(event.target.value as Theme)}>
        <option value="system">System</option>
        <option value="light">Light</option>
        <option value="dark">Dark</option>
      </select>
    </label>
  );
}
