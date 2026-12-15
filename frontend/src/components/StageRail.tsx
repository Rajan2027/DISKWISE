import type { ReactNode } from "react";
import { Link } from "react-router-dom";

export type Stage = {
  label: string;
  value: ReactNode;          // measured quantity, shown in monospace
  note: string;              // short status text; blocked stages say what is missing
  blocked?: boolean;
  href?: string;             // in-page anchor
  to?: string;               // route
};

/** Ordered pipeline stages with live counts. Status is conveyed in words, not by colour alone. */
export function StageRail({ stages, label }: { stages: Stage[]; label: string }) {
  return (
    <ol className="dw-stages" aria-label={label}>
      {stages.map((s, i) => {
        const inner = (
          <>
            <span className="dw-stage-n" aria-hidden="true">{i + 1}</span>
            <span className="dw-stage-label">{s.label}</span>
            <span className="dw-stage-value">{s.blocked ? "—" : s.value}</span>
            <span className="dw-stage-note">{s.note}</span>
          </>
        );
        return (
          <li key={s.label} data-blocked={s.blocked || undefined}>
            {s.to ? <Link to={s.to}>{inner}</Link> : <a href={s.href ?? "#"}>{inner}</a>}
          </li>
        );
      })}
    </ol>
  );
}
