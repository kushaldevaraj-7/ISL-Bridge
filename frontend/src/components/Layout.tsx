import {
  Activity,
  Hand,
  History as HistoryIcon,
  Info,
  LayoutDashboard,
  Mic,
  RefreshCw,
  Volume2,
} from "lucide-react";
import { NavLink, Outlet, useLocation } from "react-router-dom";
import { useSystem } from "../hooks/useSystem";

const NAV_ITEMS = [
  {
    to: "/",
    label: "Dashboard",
    description: "System overview",
    icon: LayoutDashboard,
    end: true,
  },
  {
    to: "/live",
    label: "Live Sign Recognition",
    description: "Camera → text",
    icon: Hand,
  },
  {
    to: "/speech-to-sign",
    label: "Speech to Sign",
    description: "Voice → ISL clips",
    icon: Mic,
  },
  {
    to: "/text-to-speech",
    label: "Text to Speech",
    description: "Text → voice",
    icon: Volume2,
  },
  {
    to: "/history",
    label: "Recognition History",
    description: "Local transcript log",
    icon: HistoryIcon,
  },
  {
    to: "/performance",
    label: "Model Performance",
    description: "Measured results only",
    icon: Activity,
  },
  {
    to: "/about",
    label: "About",
    description: "Scope, method, limits",
    icon: Info,
  },
] as const;

const PAGE_META: Record<string, { section: string; title: string }> = {
  "/": { section: "Overview", title: "Communication dashboard" },
  "/live": { section: "Sign → text", title: "Live sign recognition" },
  "/speech-to-sign": { section: "Speech → sign", title: "Speech to sign" },
  "/text-to-speech": { section: "Text → speech", title: "Text to speech" },
  "/history": { section: "Records", title: "Recognition history" },
  "/performance": { section: "Evaluation", title: "Model performance" },
  "/about": { section: "Project", title: "About ISL Bridge" },
};

export function Layout() {
  const location = useLocation();
  const { health, loading, error, lastUpdated, refresh } = useSystem();
  const meta = PAGE_META[location.pathname] ?? {
    section: "ISL Bridge",
    title: "Page not found",
  };
  const online = Boolean(health) && !error;
  const statusText = loading && !health ? "Connecting…" : online ? "Backend online" : "Backend offline";

  return (
    <div className="app-shell">
      <a className="skip-link" href="#main-content">
        Skip to main content
      </a>

      <aside className="sidebar">
        <div className="brand">
          <span className="brand__mark" aria-hidden="true">
            <Hand size={24} />
          </span>
          <span className="brand__text">
            <strong>ISL Bridge</strong>
            <small>Indian Sign Language</small>
          </span>
        </div>

        <nav className="nav" aria-label="Primary">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.to}
                to={item.to}
                end={"end" in item ? item.end : false}
                className={({ isActive }) => `nav-link${isActive ? " is-active" : ""}`}
              >
                <Icon size={18} aria-hidden="true" />
                <span className="nav-link__copy">
                  <span>{item.label}</span>
                  <small>{item.description}</small>
                </span>
              </NavLink>
            );
          })}
        </nav>

        <div className="sidebar__footer">
          <div className={`connection ${online ? "is-online" : "is-offline"}`}>
            <span className="connection__dot" aria-hidden="true" />
            <div>
              <strong>{statusText}</strong>
              <small>{health ? `v${health.version}` : "API not reached"}</small>
            </div>
          </div>
          <p className="sidebar__note">
            Research prototype. Limited-vocabulary template recognition — not a certified
            ISL interpreter.
          </p>
          <a className="sidebar__link" href="/docs" target="_blank" rel="noreferrer">
            API documentation
          </a>
        </div>
      </aside>

      <div className="main">
        <header className="topbar">
          <div className="topbar__heading">
            <span className="topbar__section">{meta.section}</span>
            <h1 className="topbar__title">{meta.title}</h1>
          </div>
          <div className="topbar__actions">
            <span className="topbar__updated">
              {lastUpdated
                ? `Updated ${lastUpdated.toLocaleTimeString([], {
                    hour: "2-digit",
                    minute: "2-digit",
                    second: "2-digit",
                  })}`
                : "Waiting for backend"}
            </span>
            <button
              type="button"
              className="btn btn-ghost btn-sm"
              onClick={() => void refresh()}
              disabled={loading}
            >
              <RefreshCw size={15} className={loading ? "spin" : ""} aria-hidden="true" />
              Refresh
            </button>
            <span className={`badge ${online ? "badge--ok" : "badge--bad"}`}>
              <span className="badge__dot" aria-hidden="true" />
              {online ? "Online" : "Offline"}
            </span>
          </div>
        </header>

        <main className="content" id="main-content">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
