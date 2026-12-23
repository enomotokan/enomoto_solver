"""試作 AGEFIT の P58 の表: python3 p58_summ.py <res_p58_*.jsonl ...>
def と fnew の組を、道筋 (状態とノード数) が同じ問題と変わった問題に分け、秒の比 (fnew / def、どちらも 1 秒未満は 1 秒) の相乗平均と、
変わった問題の行 (時間切れなら終わりの目的値と限界) を出す。同じ問題は比を 1 とした相乗平均も出す。"""
import json, math, sys
R = {}
for fn in sys.argv[1:]:
    for l in open(fn):
        r = json.loads(l); R[(r["problem"], r["seed"], r["cfg"])] = r
gm = lambda x: math.exp(sum(map(math.log, x)) / len(x)) if x else float("nan")
same, moved = [], []
for (p, s, c) in sorted(R):
    if c != "def" or (p, s, "fnew") not in R: continue
    d, f = R[(p, s, "def")], R[(p, s, "fnew")]
    rt = max(1, f["time"] or 600) / max(1, d["time"] or 600)
    (same if (d["nodes"], d["status"]) == (f["nodes"], f["status"]) else moved).append((p, s, d, f, rt))
print(f"道筋が同じ {len(same)} 問: 秒の比の相乗平均 {gm([x[4] for x in same]):.3f} (幅 {min(x[4] for x in same):.3f}〜{max(x[4] for x in same):.3f})" if same else "道筋が同じ 0 問")
allr = [x[4] for x in moved] + [1.0] * len(same)
print(f"道筋が変わった {len(moved)} 問: 秒の比の相乗平均 {gm([x[4] for x in moved]):.3f}。同じ問題を 1 とした全体の相乗平均 {gm(allr):.4f}")
print("| 問題 | 種 | def 状態 秒 ノード | fnew 状態 秒 ノード | 比 | def 目的値 / 限界 | fnew 目的値 / 限界 |")
print("|---|---|---|---|---|---|---|")
for p, s, d, f, rt in moved:
    g = lambda r: f"{r['obj']:.6g} / {r['bound']:.6g}" if r["status"] != "optimal" and r["obj"] is not None and r["bound"] is not None else ""
    print(f"| {p} | {s} | {d['status']} {d['time']:.1f} {d['nodes']} | {f['status']} {f['time']:.1f} {f['nodes']} | {rt:.3f} | {g(d)} | {g(f)} |")
