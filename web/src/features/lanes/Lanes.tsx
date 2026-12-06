import { motion, useReducedMotion } from "framer-motion";
import type { Split } from "../../shared/types";
import { eurm, num, pct } from "../../shared/format";
import styles from "./Lanes.module.css";

const FATES = [
  { key: "won", label: "Won, at a profit", color: "var(--won)" },
  { key: "loss", label: "Won, at a loss", color: "var(--loss)" },
  { key: "lost", label: "Bid and lost", color: "var(--lost)" },
  { key: "idle", label: "Never bid", color: "var(--idle)" },
] as const;
type Fate = (typeof FATES)[number]["key"];

function fates(s: Split, d: string): Record<Fate, number> {
  const g = (k: string) => s.designs[d][k].mean ?? 0;
  const lanes = g("lanes"), bid = lanes * g("lanes_bid_share"), won = g("lanes_won"), loss = g("won_at_loss");
  return { won: Math.max(won - loss, 0), loss, lost: Math.max(bid - won, 0), idle: Math.max(lanes - bid, 0) };
}

/** Where every lane of the quarter ended up, for the three designs that matter. One row per design, one segment per fate. */
export function Lanes({ s, names }: { s: Split; names: Record<string, string> }) {
  const reduce = useReducedMotion();
  const order = ["platform", "manual", "agent_alone"].filter((d) => s.designs[d]);
  return (
    <figure className={styles.fig} aria-labelledby="lanes-cap">
      <figcaption id="lanes-cap" className={styles.cap}>
        Every lane in a quarter, by what happened to it. Mean of {s.seeds.length} seeds, {num(s.designs.platform.lanes.mean)} lanes.
      </figcaption>
      <ul className={styles.legend} aria-label="Legend">
        {FATES.map((f) => (
          <li key={f.key}><span className={styles.swatch} style={{ background: f.color }} data-fate={f.key} />{f.label}</li>
        ))}
      </ul>
      <ol className={styles.rows}>
        {order.map((d, i) => {
          const f = fates(s, d);
          const total = f.won + f.loss + f.lost + f.idle || 1;
          const profit = s.designs[d].gross_profit.mean;
          return (
            <li key={d} className={styles.row}>
              <div className={styles.head}>
                <span className={d === "platform" ? styles.strong : undefined}>{names[d]}</span>
                <span className={`${styles.profit} num`} data-negative={(profit ?? 0) < 0 || undefined}>{eurm(profit)}</span>
              </div>
              <div className={styles.bar} role="img" aria-label={`${names[d]}: ${FATES.map((x) => `${x.label} ${num(f[x.key])}`).join(", ")}`}>
                {FATES.map((x, j) => (
                  <motion.span
                    key={x.key}
                    className={styles.seg}
                    data-fate={x.key}
                    style={{ background: x.color, flexBasis: `${(100 * f[x.key]) / total}%` }}
                    initial={reduce ? false : { scaleX: 0 }}
                    animate={{ scaleX: 1 }}
                    transition={{ duration: 0.45, delay: 0.15 + i * 0.12 + j * 0.06, ease: [0.2, 0, 0, 1] }}
                    title={`${x.label}: ${num(f[x.key])} lanes (${pct(f[x.key] / total)})`}
                  />
                ))}
              </div>
              <p className={`${styles.facts} num`}>
                {num(f.won)} won at a profit, {num(f.loss)} at a loss, {pct((f.won + f.loss + f.lost) / total)} of lanes bid
              </p>
            </li>
          );
        })}
      </ol>
    </figure>
  );
}
