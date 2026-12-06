export type CI = { mean: number | null; lo: number | null; hi: number | null; n: number };
export type Reading = {
  workbooks: Record<string, CI>;
  ports: Record<"right" | "wrong" | "asked", CI>;
  replies: Record<string, { exact: CI; lines: CI; left_for_model: CI }>;
};
export type Split = {
  split: string;
  seeds: number[];
  designs: Record<string, Record<string, CI>>;
  paired: Record<string, CI>;
  layouts: Record<string, number>;
  win_model_n: number;
  reading?: Reading;
};
export type Claim = { id: string; owner: string; claim: string; value: number | boolean | null; against: number | boolean | null; passed: boolean };
export type Report = {
  primary: "dev" | "heldout";
  dev: Split;
  heldout: Split | null;
  claims: Claim[];
  names: Record<string, string>;
  what: Record<string, string>;
  formats: Record<string, string>;
  layouts: Record<string, string>;
};
