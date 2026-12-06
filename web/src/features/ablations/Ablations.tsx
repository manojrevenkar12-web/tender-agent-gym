import type { Split } from "../../shared/types";
import { eurk, eurm, num } from "../../shared/format";
import styles from "./Ablations.module.css";

/** bad: the sign of a change that hurts. */
const COLS = [
  { key: "gross_profit", label: "Gross profit", fmt: (v: number | null) => eurm(v, true), bad: -1, flat: 5e4 },
  { key: "lanes_won", label: "Lanes won", fmt: (v: number | null) => num(v, 0, true), bad: -1, flat: 0.5 },
  { key: "won_at_loss", label: "Won at a loss", fmt: (v: number | null) => num(v, 0, true), bad: 1, flat: 0.5 },
  { key: "margin_leak", label: "Margin leaked", fmt: (v: number | null) => eurk(v, true), bad: 1, flat: 5e3 },
  { key: "wrong_port_bids", label: "Wrong port", fmt: (v: number | null) => num(v, 0, true), bad: 1, flat: 0.5 },
  { key: "duplicate_emails", label: "Sent twice", fmt: (v: number | null) => num(v, 0, true), bad: 1, flat: 0.5 },
  { key: "quotes_lost", label: "Rate lines lost", fmt: (v: number | null) => num(v, 0, true), bad: 1, flat: 0.5 },
  { key: "analyst_hours", label: "Analyst hours", fmt: (v: number | null) => num(v, 0, true), bad: 1, flat: 0.5 },
];

/** The tender agent with one switch changed, against the full agent on the same quarter. */
export function Ablations({ s, names }: { s: Split; names: Record<string, string> }) {
  const rows = Object.keys(s.designs).filter((k) => k.startsWith("platform_"));
  const tone = (c: (typeof COLS)[number], v: number | null) => {
    if (v == null || Math.abs(v) < c.flat) return styles.flat;
    return Math.sign(v) === c.bad ? styles.worse : styles.better;
  };
  return (
    <div className={styles.wrap}>
      <table className={styles.table}>
        <caption className="sr">Change against the full tender agent when one switch is changed</caption>
        <thead><tr><th scope="col">Switch changed</th>{COLS.map((c) => <th key={c.key} scope="col">{c.label}</th>)}</tr></thead>
        <tbody>
          {rows.map((k) => (
            <tr key={k}>
              <th scope="row">{cap1(names[k].replace("Agent, ", ""))}</th>
              {COLS.map((c) => {
                const ci = s.paired[`${k}.${c.key}`];
                return (
                  <td key={c.key} className={`num ${tone(c, ci?.mean ?? null)}`} title={ci ? `95% interval ${c.fmt(ci.lo)} to ${c.fmt(ci.hi)}` : undefined}>
                    {c.fmt(ci?.mean ?? null)}
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
      <p className={styles.note}>A quarter, against the full agent on the same tenders and the same carriers. Red is worse, green better; hover a cell for its interval.</p>
    </div>
  );
}

const cap1 = (t: string) => t.charAt(0).toUpperCase() + t.slice(1);
