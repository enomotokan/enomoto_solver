"""腕 1 と腕 0 の比べ: python3 tab.py res_<札>.jsonl [--each]。時間切れは上限の秒として幾何平均の比 (1/0) を出す (片方だけ時間切れなら比は目安)"""
import json, math, sys
R = {tuple(json.loads(l)["key"]): json.loads(l) for l in open(sys.argv[1])}; G = {}
T = lambda r: r["tl"] if r["result"].get("status") != "optimal" else max(r["result"]["time"], 0.01)
for (p, th, sd, a), r in sorted(R.items()):
    b = R.get((p, th, sd, "0"))
    if a == "0" or not b: continue
    G.setdefault((a, th, sd), []).append((T(r), T(b), r["result"].get("status") == "optimal", b["result"].get("status") == "optimal")); G.setdefault((a, th, "計"), []).append(G[a, th, sd][-1])
    if "--each" in sys.argv: print(p, th + "T", sd, a, f"既定 {T(b):.1f}{'' if b['result'].get('status') == 'optimal' else '(時間切れ)'} → {T(r):.1f}{'' if r['result'].get('status') == 'optimal' else '(時間切れ)'}")
for k, v in sorted(G.items()): print(*k, f"n {len(v)} 解けた数 既定 {sum(x[3] for x in v)} → {sum(x[2] for x in v)}、秒の比 {math.exp(sum(math.log(x[0] / x[1]) for x in v) / len(v)):.4f}")
