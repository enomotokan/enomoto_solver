"""LCGTHREAD の比べの集計: python summ.py [res.jsonl] → 標準出力 (Markdown の表)。
- 問題・種ごとに def と thr の状態・秒・木のノード数・LCG に回った秒 (def は取り分の LCG の秒 = LCGSHARE: の lcg_secs、thr は専用のスレッドの秒)・
  thr の閉じた時刻・衝突・学んだ節・確かめられない葉。
- ずらし 10 秒の幾何平均比 (thr / def、解けない回は 300 秒)。"""
import json, math, sys
R = {}
for l in open(sys.argv[1] if len(sys.argv) > 1 else "res.jsonl"):
    if l.strip():
        r = json.loads(l); R[(r["problem"], r["cfg"], r["seed"])] = r
def solved(r): return r["result"].get("status") in ("optimal", "infeasible") and (r["result"].get("time") or 1e9) <= r["tl"] + 1e-6
def t(r): return min(r["result"]["time"], r["tl"]) if solved(r) else r["tl"]
def f(r): return f"{t(r):.1f}" + ("" if solved(r) else " 未")
print("| 問題 | 種 | def 秒 | thr 秒 | 比 | ノード def / thr | LCG 秒 def / thr | thr 閉じた時刻 | thr 衝突 | thr 学んだ節 (木へ) | thr 確かめられない葉 / 葉の LP 秒 |")
print("|---|---|---|---|---:|---|---|---|---:|---|---|")
logs = []; na = nb = 0
for (p, c, s) in sorted(k for k in R if k[1] == "def_t4"):
    a, b = R[(p, "thr_t4", s)], R[(p, "def_t4", s)]
    q = (t(a) + 10) / (t(b) + 10); logs.append(math.log(q)); na += solved(a); nb += solved(b)
    th = a["result"].get("thread") or {}
    ls = lambda r: (r["result"].get("share") or {}).get("lcg_secs")
    print(f"| {p} | {s} | {f(b)} | {f(a)} | {q:.2f} | {b['result'].get('nodes')} / {a['result'].get('nodes')} | {ls(b)} / {th.get('lcg_secs')} | {th.get('closed_at')} | "
          f"{th.get('conflicts')} | {th.get('learned')} ({th.get('tree_clauses')}) | {th.get('unknown_leaves')} / {th.get('leaf_lp_secs')} |")
n = len(logs); m = sum(logs) / n; sd = (sum((x - m) ** 2 for x in logs) / (n - 1)) ** 0.5; h = 1.96 * sd / n ** 0.5
print(f"\n回 {n}、解けた def {nb} / thr {na}、ずらし 10 秒の幾何平均比 (thr / def) {math.exp(m):.3f} [{math.exp(m - h):.3f}, {math.exp(m + h):.3f}]")
