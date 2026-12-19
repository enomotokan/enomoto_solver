"""coll2017 の結果を正解の値 (solu.json、MIPLIB 2017 の miplib2017-v38.solu から) と照らす: python analysis/coll2017_20261219/check.py [res_*.jsonl ...]
(引数がなければ res_s*.jsonl を全部読む)。
- 誤答の候補 (見つけたら HEAD5 に知らせる。比べ先の誤りは元の問題に代入して確かめ、REFBAD として分ける):
  - 正解が opt: optimal で目的値が違う (相対 1e-6、rel240d の summ.py の same と同じ)、infeasible と言った、
    時間切れなどでも解の値が最適値より良い (最小化の向きで 1e-6 を越えて小さい)。
  - 正解が inf: optimal・feasible の解を返した。
- crash・killed・fetch_error は数を出す (誤答ではない)。
- 最後に、腕ごとの状態の数と、正解が opt の問題で解けた (optimal) 数を出す。
向き: solu の値は元の問題の向き。結果の objective も元の問題の向き (run_miplib_benchmark の worker の出力) とみる。"""
import collections, glob, json, math, sys
from pathlib import Path
D = Path(__file__).resolve().parent
SOLU = json.loads((D / "solu.json").read_text())
files = sys.argv[1:] or sorted(glob.glob(str(D / "res_s*.jsonl")))
same = lambda a, b: abs(a - b) <= 1e-6 * max(1.0, abs(a), abs(b))
bad, other, cnt, solved = [], collections.Counter(), collections.Counter(), collections.Counter()
for f in files:
    for l in open(f, encoding="utf-8"):
        if not l.strip(): continue
        r = json.loads(l); p, cfg, res = r["problem"], r["cfg"], r["result"]
        st = str(res.get("status") or "").lower()  # HiGHS の "Optimal"・"Time limit reached" などを当方の名前にそろえる (rel240d の summ.py と同じ)
        st = {"time limit reached": "time_limit"}.get(st, st)
        o = res.get("objective")
        o = o if isinstance(o, (int, float)) and math.isfinite(o) else None  # 解なしの HiGHS は inf を返す
        cnt[(cfg, st)] += 1
        s = SOLU.get(p)
        if st in ("crash", "killed", "fetch_error"): other[(cfg, st)] += 1
        if not s: continue
        if s["kind"] == "opt":
            if st == "optimal": solved[cfg] += 1
            if st == "optimal" and o is not None and not same(o, s["value"]): bad.append((p, cfg, st, o, s))
            elif st == "infeasible": bad.append((p, cfg, st, o, s))
            elif o is not None and o < s["value"] - 1e-6 * max(1.0, abs(s["value"])) and st != "optimal":
                bad.append((p, cfg, st, o, s))
        elif s["kind"] == "inf" and (st in ("optimal", "feasible") or o is not None):  # 解の値を持てば誤り
            bad.append((p, cfg, st, o, s))
print(f"読んだ: {', '.join(Path(f).name for f in files)}")
print(f"誤答の候補 {len(bad)} 件")
for b in bad: print("  BAD", *b)
print("crash・killed・fetch_error:", dict(other) or "なし")
for cfg in sorted({c for c, _ in cnt}):
    print(f"  {cfg}: " + ", ".join(f"{st} {n}" for (c, st), n in sorted(cnt.items()) if c == cfg) + f" (正解 opt で optimal {solved[cfg]})")
