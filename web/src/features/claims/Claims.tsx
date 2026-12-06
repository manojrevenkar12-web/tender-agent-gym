import type { Claim } from "../../shared/types";
import styles from "./Claims.module.css";

export function Claims({ claims, primary }: { claims: Claim[]; primary: string }) {
  const held = claims.filter((c) => c.passed).length;
  const f = (v: Claim["value"]) => (v == null ? "–" : typeof v === "number" ? v.toFixed(3) : String(v));
  return (
    <div className={styles.wrap}>
      <p className={styles.sum}><b className="num">{held} of {claims.length}</b> hold on the {primary === "heldout" ? "held-out seeds, run once" : "development seeds"}.</p>
      <ul className={styles.list}>
        {claims.map((c) => (
          <li key={c.id} className={c.passed ? styles.pass : styles.fail}>
            <span className={styles.mark} aria-label={c.passed ? "Held" : "Did not hold"}>{c.passed ? "Held" : "Missed"}</span>
            <span>{c.claim}</span>
            <span className={`${styles.v} num`}>{f(c.value)} <small>vs {f(c.against)}</small></span>
          </li>
        ))}
      </ul>
    </div>
  );
}
