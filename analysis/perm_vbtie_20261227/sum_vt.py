"""既定と試作 (vt) の (秒 + 10) の幾何平均の比を、並び (×1・q1・q2) ごとと合わせて出す。python3 sum_vt.py 結果.jsonl [分母の問題数 (既定 58)]
結果にない組 (VB01 の潜りに入らず道筋が同じ組) は比 1 として分母に入れる。時間切れは上限の秒。"""
import json, math, re, sys
N = int(sys.argv[2]) if len(sys.argv) > 2 else 58
R = {}
for l in open(sys.argv[1]):
    d = json.loads(l); R[d["problem"], d["seed"], d["tag"]] = d
def sec(d): return min(d["result"].get("time", d["tl"]) if d["result"].get("status") in ("optimal", "infeasible") else d["tl"], d["tl"])
A = {}
for (p, s, t), d in R.items():
    if t != "vt" or (p, s, "def") not in R: continue
    b = R[p, s, "def"]; q = p.split("__")[1] if "__" in p else "x1"
    dv = [l for l in d.get("vb", []) if " dives, " in l]
    m = re.search(r"(\d+) dives, (\d+) impr.* -> (\S+), fixable literals (\d+) -> (\d+) of (\d+).*\((\S+)s\)$", dv[0]) if dv else None
    r = math.log((sec(d) + 10) / (sec(b) + 10)); A.setdefault(q, []).append(r)
    same = b["result"].get("nodes") == d["result"].get("nodes") and b["result"].get("root_bound") == d["result"].get("root_bound")
    print(f"{p:24s} 既定 {sec(b):6.2f} vt {sec(d):6.2f} 比 {math.exp(r):.3f} ノード {b['result'].get('nodes')}→{d['result'].get('nodes')} 目的 {b['result'].get('objective')}→{d['result'].get('objective')}"
          f" {b['result'].get('status')}/{d['result'].get('status')} | " + (f"潜り {m[1]} 良化 {m[2]} 固定 {m[4]}→{m[5]}/{m[6]} {m[7]}s" if m else "潜りなし") + (" 採用" if dv and ", kept" in dv[0] else "") + (" 同じ道" if same else ""))
for q in sorted(A): print(q, "組", len(A[q]), "比 (測った組だけ) %.4f" % math.exp(sum(A[q]) / len(A[q])), f"比 ({N} 問で) %.4f" % math.exp(sum(A[q]) / N))
al = [x for v in A.values() for x in v]
if al: print("合計 比 (%d 組で) %.4f" % (N * len(A), math.exp(sum(al) / (N * len(A)))))
