import type { LucideIcon } from "lucide-react";
import {
  AlertTriangle,
  CheckCircle2,
  Info,
  Loader2,
  XCircle,
} from "lucide-react";
import type { ReactNode } from "react";

export type BadgeTone = "ok" | "warn" | "bad" | "neutral" | "accent";

export function Card({
  children,
  className = "",
  id,
}: {
  children: ReactNode;
  className?: string;
  id?: string;
}) {
  return (
    <section className={`card ${className}`} id={id}>
      {children}
    </section>
  );
}

export function SectionHeader({
  title,
  subtitle,
  icon: Icon,
  action,
}: {
  title: string;
  subtitle?: ReactNode;
  icon?: LucideIcon;
  action?: ReactNode;
}) {
  return (
    <div className="section-header">
      <div className="section-header__text">
        <h2>
          {Icon ? (
            <span className="section-header__icon" aria-hidden="true">
              <Icon size={18} />
            </span>
          ) : null}
          {title}
        </h2>
        {subtitle ? <p>{subtitle}</p> : null}
      </div>
      {action ? <div className="section-header__action">{action}</div> : null}
    </div>
  );
}

export function Badge({
  children,
  tone = "neutral",
  dot = false,
  title,
}: {
  children: ReactNode;
  tone?: BadgeTone;
  dot?: boolean;
  title?: string;
}) {
  return (
    <span className={`badge badge--${tone}`} title={title}>
      {dot ? <span className="badge__dot" aria-hidden="true" /> : null}
      {children}
    </span>
  );
}

export function Stat({
  label,
  value,
  hint,
  icon: Icon,
  tone,
}: {
  label: string;
  value: ReactNode;
  hint?: ReactNode;
  icon?: LucideIcon;
  tone?: "accent" | "warn" | "bad" | "ok";
}) {
  return (
    <div className={`stat ${tone ? `stat--${tone}` : ""}`}>
      <div className="stat__top">
        <span className="stat__label">{label}</span>
        {Icon ? (
          <span className="stat__icon" aria-hidden="true">
            <Icon size={17} />
          </span>
        ) : null}
      </div>
      <div className="stat__value">{value}</div>
      {hint ? <div className="stat__hint">{hint}</div> : null}
    </div>
  );
}

export function Progress({
  value,
  label,
  tone = "accent",
}: {
  value: number;
  label?: string;
  tone?: "accent" | "warn" | "bad" | "ok";
}) {
  const percent = Math.max(0, Math.min(100, Math.round(value * 100)));
  return (
    <div className={`progress progress--${tone}`}>
      {label ? (
        <div className="progress__head">
          <span>{label}</span>
          <span className="mono">{percent}%</span>
        </div>
      ) : null}
      <div
        className="progress__track"
        role="progressbar"
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={percent}
        aria-label={label ?? "Progress"}
      >
        <div className="progress__fill" style={{ width: `${percent}%` }} />
      </div>
    </div>
  );
}

const NOTE_ICONS = {
  info: Info,
  ok: CheckCircle2,
  warn: AlertTriangle,
  bad: XCircle,
} as const;

export function Note({
  tone = "info",
  title,
  children,
}: {
  tone?: "info" | "ok" | "warn" | "bad";
  title?: string;
  children: ReactNode;
}) {
  const Icon = NOTE_ICONS[tone];
  return (
    <div className={`note note--${tone}`} role={tone === "bad" ? "alert" : undefined}>
      <Icon size={18} aria-hidden="true" />
      <div>
        {title ? <strong>{title}</strong> : null}
        <div className="note__body">{children}</div>
      </div>
    </div>
  );
}

export function EmptyState({
  icon: Icon,
  title,
  children,
  action,
}: {
  icon: LucideIcon;
  title: string;
  children?: ReactNode;
  action?: ReactNode;
}) {
  return (
    <div className="empty-state">
      <span className="empty-state__icon" aria-hidden="true">
        <Icon size={26} />
      </span>
      <h3>{title}</h3>
      {children ? <p>{children}</p> : null}
      {action ? <div className="empty-state__action">{action}</div> : null}
    </div>
  );
}

export function Spinner({ label = "Loading" }: { label?: string }) {
  return (
    <span className="spinner" role="status">
      <Loader2 size={16} className="spin" aria-hidden="true" />
      <span>{label}</span>
    </span>
  );
}

export function LivenessDot({ active, label }: { active: boolean; label: string }) {
  return (
    <span className={`liveness ${active ? "is-active" : ""}`}>
      <span className="liveness__dot" aria-hidden="true" />
      {label}
    </span>
  );
}
