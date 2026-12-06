import { AnimatePresence, motion } from "framer-motion";
import { useMemo, useState } from "react";
import type { Split } from "../../shared/types";
import { eurk, eurm, num } from "../../shared/format";
import styles from "./Designs.module.css";

const METRICS = [
  { key: "gross_profit", label: "Gross profit", fmt: (v: number | null) => eurm(v), higher: true },
  { key: "profit_after_costs", label: "After people and model costs", fmt: (v: number | null) => eurm(v), higher: true },
  { key: "lanes_won", label: "Lanes won", fmt: (v: number | null) => num(v), higher: true },
  { key: "margin_leak", label: "Margin leaked", fmt: (v: number | null) => eurk(v), higher: false },
  { key: "won_at_loss", label: "Won at a loss", fmt: (v: number | null) => num(v), higher: false },
  { key: "analyst_hours", label: "Analyst hours", fmt: (v: number | null) => num(v), higher: false },
  { key: "duplicate_emails", label: "Emails sent twice", fmt: (v: number | null) => num(v), higher: false },
  { key: "wrong_port_bids", label: "Wrong port", fmt: (v: number | null) => num(v), higher: false },
];
const COLOR: Record<string, string> = { platform: "var(--won)", manual: "var(--analysts)", agent_alone: "var(--loss)" };

export function Designs({ s, names, what }: { s: Split; names: Record<string, string>; what: Record<string, string> }) {
  const [metric, setMetric] = useState(METRICS[0]);
  const rows = useMemo(() => Object.keys(s.designs).sort((a, b) => ((s.designs[a][metric.key].mean ?? 0) - (s.designs[b][metric.key].mean ?? 0)) * (metric.higher ? -1 : 1)), [s, metric]);
  const max = Math.max(...rows.map((d) => Math.abs(s.designs[d][metric.key].hi ?? s.designs[d][metric.key].mean ?? 0)), ...rows.map((d) => Math.abs(s.designs[d][metric.key].lo ?? 0)), 1e-9);
  return (
    <div className={styles.wrap}>
      <div className={styles.tabs} role="tablist" aria-label="Metric">
        {METRICS.map((m) => (
          <button key={m.key} role="tab" aria-selected={m.key === metric.key} className={m.key === metric.key ? styles.on : undefined} onClick={() => setMetric(m)}>{m.label}</button>
        ))}
      </div>
      <ol className={styles.list} aria-label={metric.label}>
        <AnimatePresence initial={false}>
          {rows.map((d) => {
            const c = s.designs[d][metric.key];
            const color = COLOR[d] ?? "var(--other)";
            return (
              <motion.li key={d} layout transition={{ duration: 0.25, ease: [0.4, 0, 0.2, 1] }} className={styles.row}>
                <div className={styles.name}><span className={d === "platform" ? styles.strong : undefined}>{names[d]}</span>{what[d] && <small>{what[d]}</small>}</div>
                <div className={styles.track} title={`${names[d]}: ${metric.fmt(c.mean)} (95% interval ${metric.fmt(c.lo)} to ${metric.fmt(c.hi)})`}>
                  <span className={styles.bar} style={{ width: `${(100 * Math.max(c.mean ?? 0, 0)) / max}%`, background: color }} />
                  {c.lo != null && c.hi != null && <span className={styles.ci} style={{ left: `${(100 * Math.max(c.lo, 0)) / max}%`, width: `${(100 * (c.hi - Math.max(c.lo, 0))) / max}%` }} />}
                </div>
                <span className={`${styles.value} num`}>{metric.fmt(c.mean)}</span>
              </motion.li>
            );
          })}
        </AnimatePresence>
      </ol>
      <p className={styles.note}>Bar: mean over {s.seeds.length} seeds; line: 95% interval. {metric.higher ? "Higher is better here; a loss shows as an empty bar and a negative number." : "Lower is better here."}</p>
    </div>
  );
}
