"""scan.jsonl のまとめ: 閉じた割合 (%) = (足した LP − 元の LP) / (最適値 − 元の LP)"""
import json, os, sys
D = os.path.dirname(os.path.abspath(__file__)); opt = {}
for l in open(D + "/../../coll2017_20261219/raw/miplib2017-v38.solu"):
    w = l.split()
    if len(w) > 2 and w[0] in ("=opt=", "=best="): opt[w[1]] = float(w[2])
R = [json.loads(l) for l in open(D + "/" + (sys.argv[1:] or ["scan.jsonl"])[0])]; A = [r for r in R if r.get("cyc") or abs((r.get("lift") or 0) - (r.get("lp") or 0)) > 1e-4 * max(1, abs(r.get("lp") or 0)) and r.get("lift") is not None]
print("見た", len(R), "弧あり", sum(bool(r.get("arcs")) for r in R), "閉路あり", sum(bool(r.get("cyc")) for r in R), "閉路はないがアで LP が動く", sum(not r.get("cyc") for r in A), "途中で失敗", [(r["p"], (r.get("err") or "")[-80:]) for r in R if not r.get("done")])
def f(r, k):
    z, l, o = r.get(k), r.get("lp"), opt.get(r["p"])
    if z is None or l is None: return "-"
    if o is None or abs(o - l) < 1e-9: return f"+{abs(z - l):.4g}"
    return f"{100 * (z - l) / (o - l):.2f}"
print("| 問題 | 弧 (閉路) | 節点 | 組のある節点 | 元の LP | 最適 | ア | イ | ウ | 全部 | 参考 dl | カット数 (全部) | 秒 LP/ア/イ/ウ/全部 |\n|" + "---|" * 13)
for r in sorted(A, key=lambda r: -max([0] + [abs((r.get(k) or 0) - r["lp"]) / max(1e-9, abs(opt.get(r["p"], 1e30) - r["lp"])) for k in ("lift", "all", "cap", "sec")]) if r.get("lp") is not None else 1):
    print(f"| {r['p']} | {r['arcs']} ({r['cyc']}) | {r['nodes']} | {r['grp']} | {r.get('lp')} | {opt.get(r['p'])} | " + " | ".join(f(r, k) for k in ("lift", "sec", "cap", "all", "dl")) + f" | {r.get('all_n')} | " + "/".join(str(r.get(k)) for k in ("lpt", "lift_t", "sec_t", "cap_t", "all_t")) + " |")
