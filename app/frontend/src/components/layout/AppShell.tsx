/** App shell: sidebar + topbar + routed content + global approval dialog. */

import { useEffect, useState } from "react";
import { Outlet, useLocation } from "react-router-dom";

import { nexus } from "../../lib/api";
import { useApprovals } from "../../state/ApprovalContext";
import { useTheme } from "../../state/ThemeContext";
import { ApprovalDialog } from "../ApprovalDialog";
import { Badge, Button } from "../ui";
import { NAV_GROUPS, Sidebar } from "./Sidebar";

const ALL_ITEMS = NAV_GROUPS.flatMap((g) => g.items);

function useBackendHealth(): { online: boolean; version: string } {
  const [state, setState] = useState({ online: false, version: "" });
  useEffect(() => {
    let cancelled = false;
    const check = () => {
      nexus
        .health()
        .then((h) => {
          if (!cancelled) setState({ online: h.status === "ok" || h.status === "healthy", version: h.version });
        })
        .catch(() => {
          if (!cancelled) setState((s) => ({ ...s, online: false }));
        });
    };
    check();
    const timer = setInterval(check, 10000);
    return () => {
      cancelled = true;
      clearInterval(timer);
    };
  }, []);
  return state;
}

export function AppShell() {
  const location = useLocation();
  const { theme, toggle } = useTheme();
  const { pending } = useApprovals();
  const { online, version } = useBackendHealth();

  const current =
    ALL_ITEMS.find((item) => location.pathname.startsWith(item.to))?.label ?? "Nexus";

  return (
    <div className="app">
      <Sidebar version={version} />
      <div className="main">
        <header className="topbar">
          <span className="topbar__title">{current}</span>
          <div className="grow" />
          {pending.length > 0 ? (
            <Badge tone="warning">{pending.length} awaiting approval</Badge>
          ) : null}
          <Badge tone={online ? "success" : "danger"}>
            {online ? "Backend online" : "Backend offline"}
          </Badge>
          <Button variant="ghost" size="sm" onClick={toggle} title="Toggle theme">
            {theme === "dark" ? "☀️ Light" : "🌙 Dark"}
          </Button>
        </header>
        <main className="content">
          <Outlet />
        </main>
      </div>

      {pending.length > 0 ? <ApprovalDialog record={pending[0]} /> : null}
    </div>
  );
}
