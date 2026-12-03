/** Left navigation sidebar. */

import { NavLink } from "react-router-dom";

export interface NavItem {
  to: string;
  label: string;
  icon: string;
}

export const NAV_GROUPS: { group: string; items: NavItem[] }[] = [
  {
    group: "Workspace",
    items: [
      { to: "/chat", label: "Chat", icon: "🗨️" },
      { to: "/tasks", label: "Tasks", icon: "📋" },
      { to: "/projects", label: "Projects", icon: "📁" },
      { to: "/files", label: "Files", icon: "🗂️" },
    ],
  },
  {
    group: "Studios",
    items: [
      { to: "/media", label: "Media Studio", icon: "🎬" },
      { to: "/images", label: "Image Studio", icon: "🖼️" },
      { to: "/documents", label: "Documents", icon: "📄" },
      { to: "/autonomy", label: "Autonomy", icon: "🤖" },
      { to: "/gallery", label: "Output Gallery", icon: "🗃️" },
    ],
  },
  {
    group: "System",
    items: [
      { to: "/skills", label: "Skills", icon: "🧩" },
      { to: "/providers", label: "AI Providers", icon: "🔌" },
      { to: "/logs", label: "Logs & History", icon: "📜" },
      { to: "/settings", label: "Settings", icon: "⚙️" },
    ],
  },
];

export function Sidebar({ version }: { version: string }) {
  return (
    <aside className="sidebar">
      <div className="sidebar__brand">
        <div className="sidebar__logo">N</div>
        <div className="stack" style={{ gap: 0 }}>
          <span className="sidebar__title">Nexus</span>
          <span className="xs muted">Personal AI Agent</span>
        </div>
      </div>

      <nav className="sidebar__nav">
        {NAV_GROUPS.map((group) => (
          <div key={group.group}>
            <div className="sidebar__group">{group.group}</div>
            {group.items.map((item) => (
              <NavLink
                key={item.to}
                to={item.to}
                className={({ isActive }) => `navlink ${isActive ? "active" : ""}`}
              >
                <span className="navlink__icon">{item.icon}</span>
                <span>{item.label}</span>
              </NavLink>
            ))}
          </div>
        ))}
      </nav>

      <div className="sidebar__footer">Nexus {version || "—"}</div>
    </aside>
  );
}
