"""並べ比べ (sidebyside_20261224、4T・600 秒) で当方が解けなかった問題を、解けるまでの近さで分ける: python3 classify.py → classes.json と表。
既知の値は scripts/miplib2017-v31.solu (=opt= が最適、=best= は既知の最良で最適とは限らない)。隙間は |値 - 既知| / max(1, |既知|)。
型: I = 実行不能と分かっている (証明が足りない)、E = ノード 0 か 1 で終わった、A = 解は既知の値と一致 (下界だけ足りない)、B = 下界が既知の値と一致 (解だけ足りない)、
C = 解・下界とも既知の値の 1% 以内、D = それ以外。E は A〜D と重ねて印にする。"""
import glob, json, math, sys
from pathlib import Path
D = Path(__file__).resolve().parent; R = D.parents[1]
OWN = "csched sct2 reblock115 glass4 radiationm18 traininstance neos5 thor50dday sing326 nursesched irish s250r10 tbfp-network turia dano3_5 dano3_3 50v-10 lotsize germanrr loue kakapo".split()
S = {}
for l in open(R / "scripts/miplib2017-v31.solu"):
    t = l.split()
    if len(t) >= 2: S[t[1]] = (t[0].strip("="), float(t[2]) if len(t) > 2 else None)
rows = {}
for f in sorted(glob.glob(str(R / "analysis/sidebyside_20261224/res_*.jsonl"))):
    for l in open(f):
        r = json.loads(l)
        if r["result"].get("status") in ("crash", "fetch_error") and r["result"].get("returncode") != -9: continue
        q = rows.setdefault(r["problem"], {}); 
        if r["cfg"] not in q or r["at"] >= q[r["cfg"]]["at"]: q[r["cfg"]] = r
def ok(r): return str(r["result"].get("status")).lower() in ("optimal", "infeasible")
def num(v): return v if isinstance(v, (int, float)) and math.isfinite(v) else None
out = []
n4 = [p for p in rows if "def_t4" in rows[p]]
for p in n4:
    r = rows[p]["def_t4"]
    if ok(r): continue
    q = r["result"]; o, b = num(q.get("objective")), num(q.get("bound")); kind, v = S.get(p, ("?", None))
    gap = lambda x: abs(x - v) / max(1, abs(v)) if None not in (x, v) else None
    gp, gd = gap(o), gap(b); same = lambda g: g is not None and g <= 1e-6
    c = "I" if kind == "inf" else "?" if v is None else "A" if same(gp) else "B" if same(gd) else "C" if None not in (gp, gd) and max(gp, gd) <= .01 else "D"
    h = rows[p].get("highs_t4"); own = next((w for w in OWN if w in p), None)
    out.append(dict(p=p, cls=c, root=(q.get("nodes") or 0) <= 1, gp=gp, gd=gd, obj=o, bound=b, best=v, kind=kind, nodes=q.get("nodes"), rb=q.get("root_bound"), status=q["status"], hst=(h or {}).get("result", {}).get("status"), ht=(h or {}).get("result", {}).get("time") if h else None, own=own, last_inc=(q.get("trace") or [[None]])[-1][0]))
out.sort(key=lambda x: (x["cls"], max(g for g in (x["gp"], x["gd"]) if g is not None) if any(g is not None for g in (x["gp"], x["gd"])) else 9e9))
(D / "classes.json").write_text(json.dumps(out, ensure_ascii=False, indent=0) + "\n")
print(f"4T の行がある問題 {len(n4)}、うち当方が解けない {len(out)}")
f = lambda g: "-" if g is None else f"{100 * g:.4g}%"
for x in out:
    print("|", x["cls"] + ("・E" if x["root"] else ""), "|", x["p"], "|", f(x["gp"]), "|", f(x["gd"]), "|", x["nodes"], "|", x["last_inc"], "|", (f"{x['ht']:.0f} 秒" if str(x["hst"]).lower() in ("optimal", "infeasible") else "解けず" if x["hst"] else "-"), "|", x["kind"], "|", x["own"] or "", "|", "" if x["status"] == "time_limit" else x["status"])
