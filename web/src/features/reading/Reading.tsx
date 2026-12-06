import type { Reading as R } from "../../shared/types";
import { pct } from "../../shared/format";
import styles from "./Reading.module.css";

/** How well the rule-based readers read, before any model or person is involved. */
export function Reading({ r, formats, layouts }: { r?: R; formats: Record<string, string>; layouts: Record<string, string> }) {
  if (!r) return <p className={styles.note}>Reading was not measured for these seeds. Run <code>tender dev</code> again.</p>;
  const lay = [...new Set(Object.keys(r.workbooks).map((k) => k.split(":")[0]))].sort();
  return (
    <div className={styles.grid}>
      <div className={styles.card}>
        <h3>Tender workbooks</h3>
        <table className={styles.table}>
          <caption className="sr">Share of lanes read right, by workbook layout</caption>
          <thead><tr><th scope="col">Layout</th><th scope="col">By headers</th><th scope="col">With content typing</th></tr></thead>
          <tbody>
            {lay.map((l) => (
              <tr key={l}>
                <th scope="row">{layouts[l] ?? l}</th>
                <td className="num">{pct(r.workbooks[`${l}:headers`]?.mean, 1)}</td>
                <td className="num">{pct(r.workbooks[`${l}:content`]?.mean, 1)}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <p className={styles.note}>Content typing recognises a column by what is in it (port codes, container sizes, volumes) when the header means nothing to the parser.</p>
      </div>
      <div className={styles.card}>
        <h3>Ports as shippers write them</h3>
        <div className={styles.ports} role="img" aria-label={`Resolved ${pct(r.ports.right.mean, 1)}, asked the shipper ${pct(r.ports.asked.mean, 1)}, resolved wrongly ${pct(r.ports.wrong.mean, 1)}`}>
          <span style={{ flexBasis: pct(r.ports.right.mean, 2), background: "var(--won)" }} />
          <span style={{ flexBasis: pct(r.ports.asked.mean, 2), background: "var(--lost)" }} />
          <span style={{ flexBasis: pct(r.ports.wrong.mean, 2), background: "var(--loss)" }} />
        </div>
        <dl className={styles.dl}>
          <div><dt><span className={styles.sw} style={{ background: "var(--won)" }} />Resolved to a UN/LOCODE</dt><dd className="num">{pct(r.ports.right.mean, 1)}</dd></div>
          <div><dt><span className={styles.sw} style={{ background: "var(--lost)" }} />Asked the shipper</dt><dd className="num">{pct(r.ports.asked.mean, 1)}</dd></div>
          <div><dt><span className={styles.sw} style={{ background: "var(--loss)" }} />Resolved wrongly</dt><dd className="num">{pct(r.ports.wrong.mean, 1)}</dd></div>
        </dl>
      </div>
      <div className={styles.card}>
        <h3>Carrier replies</h3>
        <table className={styles.table}>
          <caption className="sr">Rate lines read exactly by rules, by reply format</caption>
          <thead><tr><th scope="col">Format</th><th scope="col">Read exactly</th><th scope="col">Left for a model</th></tr></thead>
          <tbody>
            {Object.entries(r.replies).sort().map(([k, v]) => (
              <tr key={k}>
                <th scope="row">{formats[k] ?? k}</th>
                <td className="num">{pct(v.exact.mean, 1)}</td>
                <td className="num">{pct(v.left_for_model.mean, 1)}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <p className={styles.note}>A line counts as exact when the all-in euro rate and the expiry date both match the carrier's truth.</p>
      </div>
    </div>
  );
}
