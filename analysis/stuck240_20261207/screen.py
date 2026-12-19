"""ふるい (計算はしない、親の依頼で 2 段に絞った 1 段目): python analysis/stuck240_20261207/screen.py → screen.json と表。
当方 = analysis/rel240c_20261204 の def_t1・def_t4 (3ebfad861、古い既定)。HiGHS 1.15.1 = vshighs_20261117 (4T、種 1) と cand1113_20261112 (4T、種 1) の
幾何平均、losses_20261123 の highs_t1・highs_t4。1T の HiGHS の記録がない問題は 4T の値で代える (HiGHS の既定 parallel=choose では木は 1 本)。
問題ごと・スレッドごとに、次のどれかなら候補 (古い既定と機械の違いを見込んで広めに):
  r  ずらし 10 秒の比 当方 / HiGHS (解けない回は 600 秒) が 1.3 以上
  h  HiGHS だけが解けた
  g  両方とも時間切れで、当方の主ギャップ (既知の最良値に対する) が HiGHS の 1.5 倍以上かつ 0.005 以上大きい、または当方だけ解がない
HiGHS の記録がない問題 (rest の 54 問のうち 48 問。ほかの 6 問は losses の 4T がある) は比べられないので、bighighs で HiGHS を測った
highschool1-aigio・ns1644855 だけを足し (型 F・G の確かめ)、ほかは「相手なし」として別に挙げる (取り直しには入れない)。
→ picked.json (問題 → 理由のリスト)。"""
import glob, json, math, collections
from pathlib import Path
D = Path(__file__).resolve().parent; A = D.parent
PR = json.loads((D / "problems.json").read_text()); SOLU = json.loads((D / "solu.json").read_text())
TL = 600.0
def solved(r): return str(r["result"].get("status", "")).lower() in ("optimal", "infeasible")
def t(r): return min(r["result"].get("time") or TL, TL) if solved(r) else TL
def pgap(obj, p):
    s = SOLU.get(p)
    if obj is None or not isinstance(obj, (int, float)) or math.isinf(obj) or not s or s.get("kind") != "opt": return None if obj is None or (isinstance(obj, float) and math.isinf(obj)) else 1.0
    b = s["value"]
    if obj == b: return 0.0
    return min(1.0, abs(obj - b) / max(abs(obj), abs(b), 1e-9))
OURS = {}
for g in glob.glob(str(A / "rel240c_20261204/res_s*.jsonl")) + glob.glob(str(A / "rel240c_20261204/res_retake_*.jsonl")):
    for l in open(g):
        if l.strip():
            r = json.loads(l)
            if r["cfg"].startswith("def_") and ((r["problem"], r["cfg"]) not in OURS or r.get("retake")): OURS[(r["problem"], r["cfg"][-2:])] = r
H = collections.defaultdict(list)
def add(pat, f):
    for g in glob.glob(str(A / pat), recursive=True):
        for l in open(g):
            try: r = json.loads(l)
            except Exception: continue  # noqa: BLE001
            th = f(r)
            if th: H[(r["problem"], th)].append(r)
add("vshighs_20261117/res_*.jsonl", lambda r: "t4" if r.get("cfg") == "highs" and r.get("tl") == 600 and r.get("seed") == 1 else None)
add("cand1113_20261112/res_*.jsonl", lambda r: "t4" if r.get("cfg") == "highs" and r.get("tl") == 600 and r.get("seed", 1) == 1 else None)
add("losses_20261123/res_s*.jsonl", lambda r: {"highs_t1": "t1", "highs_t4": "t4"}.get(r.get("cfg")))
def href(p, th):
    rs = H.get((p, th)) or (H.get((p, "t4")) if th == "t1" else None)
    if not rs: return None
    ts = [t(r) for r in rs]
    gs = [pgap(r["result"].get("objective"), p) for r in rs]
    return {"time": math.exp(sum(math.log(x) for x in ts) / len(ts)), "solved": any(solved(r) for r in rs), "allsolved": all(solved(r) for r in rs),
            "gap": min((g for g in gs if g is not None), default=None), "n": len(rs), "proxy": not H.get((p, th))}
cand = collections.defaultdict(dict); nohi = {}
for p in PR["all"]:
    for th in ("t1", "t4"):
        o = OURS[(p, th)]; h = href(p, th)
        if h is None:
            if not solved(o): nohi.setdefault(p, []).append(th)
            continue
        ot = t(o); ratio = (ot + 10) / (h["time"] + 10)
        why = []
        if ratio >= 1.3: why.append("r")
        if h["solved"] and not solved(o): why.append("h")
        if not solved(o) and not h["solved"]:
            og = pgap(o["result"].get("objective"), p)
            hg = h["gap"]
            if hg is not None and (og is None or (og >= 1.5 * hg and og >= hg + 0.005)): why.append("g")
        if why:
            cand[p][th] = {"why": "".join(why), "ratio": round(ratio, 2), "ours": [o["result"].get("status"), round(ot, 1), pgap(o["result"].get("objective"), p)],
                           "highs": [round(h["time"], 1), h["solved"], h["gap"], h["n"], h["proxy"]]}
for p in ("highschool1-aigio", "ns1644855"): cand[p]["t4"] = {"why": "b", "ratio": None, "ours": None, "highs": "bighighs_20261201 (両方とも時間切れ)"}
json.dump({p: sorted(f"{th}:{v['why']}" for th, v in d.items()) for p, d in cand.items()}, open(D / "picked.json", "w"), indent=0, ensure_ascii=False)
json.dump({"cand": cand, "no_highs_timeout": nohi}, open(D / "screen.json", "w"), indent=1, ensure_ascii=False)
c = collections.Counter(w for d in cand.values() for v in d.values() for w in v["why"])
print(f"候補 {len(cand)} 問 (1T {sum('t1' in d for d in cand.values())}・4T {sum('t4' in d for d in cand.values())})、理由の数 {dict(c)}、HiGHS の記録がなく当方が時間切れ {len(nohi)} 問")
for p, d in sorted(cand.items(), key=lambda x: -max(v["ratio"] or 0 for v in x[1].values())):
    print(p, "M" if p in PR["M"] else "rest", {th: (v["why"], v["ratio"], v["ours"] and v["ours"][0], v["ours"] and v["ours"][1], v["ours"] and v["ours"][2], v["highs"][:3] if isinstance(v["highs"], list) else v["highs"]) for th, v in d.items()})
print("HiGHS の記録なし・当方時間切れ:", nohi)
