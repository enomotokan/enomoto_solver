"""losers (HEAD5 12-25 14:56) のまとめ: python summ.py
HiGHS の秒は sidebyside_20261224 の結果 (highspy 1.16.1、同じ問題・スレッド数の行) をそのまま使う。当方は res.jsonl (FVQq) と res_Gkoa.jsonl (Gkoa)。
解けなかった回 (時間切れ・600 秒を過ぎた・killed など) は 600 秒として数える。比はいずれも (秒+10) の比。
負け = (先端+10)/(HiGHS+10) が 2 以上、または HiGHS だけが解けた (drive.py と同じ決め方)。
版どうしの比 (先端/旧版) は、両版を同じ台で続けて回した (問題, スレッド数) だけで出す。旧版の秒は横並びの元の記録ではなく、今回この台で測り直した値
(元の記録を使うと、負けた問題を選んだぶん旧版が悪く出る。測り直しでも、選んだ問題の旧版の運の悪さは平均へ戻るので、その偏りは同じ台の 2 版の比にはほぼ入らない)。
秒そのもので HiGHS より遅い組 (先端の秒 > HiGHS の秒、または HiGHS だけが解けた) も数える。"""
import glob, json, math
from pathlib import Path
D = Path(__file__).resolve().parent
SBS = D.parent / "sidebyside_20261224"
OK = ("optimal", "Optimal", "infeasible", "Infeasible")


def sec(r):
    st, t = r["result"].get("status"), r["result"].get("time")
    return (t, True) if st in OK and t is not None and t <= 600 else (600.0, False)


H = {}
for f in glob.glob(str(SBS / "res_*.jsonl")):
    if "tl1800" in f: continue
    for l in open(f):
        r = json.loads(l)
        if r.get("tl") == 600 and r["cfg"].startswith("highs_") and r["result"].get("status") not in ("crash", "fetch_error"):
            H[(r["problem"], r["cfg"][-2:])] = sec(r)
O = {}  # (問題, スレッド) → {"def": (秒, 解けた, 台), "prev": ...}
for f, who in ((D / "res.jsonl", "FVQq"), (D / "res_Gkoa.jsonl", "Gkoa")):
    if not f.exists(): continue
    for l in open(f):
        r = json.loads(l)
        if r["result"].get("status") in ("crash", "fetch_error"): continue
        k, th = r["cfg"].rsplit("_", 1)
        O.setdefault((r["problem"], th), {})[k] = sec(r) + (who,)
src = (D / "drive.py").read_text().split("JOBS = []")[0]  # 問題の並びと負けの側だけ読む (回さない)
ns = {"__file__": str(D / "drive.py")}
exec(src.replace("LIM = float(sys.argv[1]) if len(sys.argv) > 1 else 50", "LIM = 0"), ns)
PROBS, lose = ns["PROBS"], ns["lose"]


def f(x): return f"{x[0]:.0f}" if x[1] else "時間切れ"


print("| 問題 | スレッド | 負けの側 | HiGHS | 旧版 a705edf3b9 | 先端 57caf001f1 | 先端/HiGHS | 先端/旧版 | 台 | 判定 |")
print("|---|---|---|---:|---:|---:|---:|---:|---|---|")
gone, still, vr, slower, vr2 = [], [], [], [], []
for p in PROBS:
    for th in ("t1", "t4"):
        h, o = H.get((p, th)), O.get((p, th), {})
        d, pv = o.get("def"), o.get("prev")
        if d is None: print(f"| {p} | {th} | {'負け' if th in lose(p) else ''} | {f(h)} | {f(pv) if pv else ''} | (未) | | | | |"); continue
        rh = (d[0] + 10) / (h[0] + 10)
        lost = rh >= 2 or (h[1] and not d[1])
        rv = (d[0] + 10) / (pv[0] + 10) if pv else None
        if rv is not None: vr.append(math.log(rv))
        if rv is not None and (d[1] or pv[1]): vr2.append(math.log(rv))
        if th in lose(p) and (d[0] > h[0] or (h[1] and not d[1])): slower.append(f"{p} {th}")
        j = ""
        if th in lose(p): j = "負けが残る" if lost else "負けが消えた"; (still if lost else gone).append(f"{p} {th}")
        elif lost: j = "新しく負け"; still.append(f"{p} {th} (新)")
        print(f"| {p} | {th} | {'負け' if th in lose(p) else ''} | {f(h)} | {f(pv) if pv else ''} | {f(d)} | {rh:.2f} | {'' if rv is None else f'{rv:.2f}'} | {d[2]} | {j} |")
print()
if vr: print(f"先端/旧版 の (秒+10) 相乗平均 (旧版はこの台で測り直した値): {math.exp(sum(vr) / len(vr)):.3f} ({len(vr)} 組)")
if vr2: print(f"  うち、どちらかの版が解けた組だけ: {math.exp(sum(vr2) / len(vr2)):.3f} ({len(vr2)} 組。両版とも時間切れの組は比 1 として上に入っている)")
print("負け = (先端の秒+10)/(HiGHS の秒+10) が 2 以上、または HiGHS だけが解けた。負けが消えた = 負けの側でこれに当たらなくなった")
print(f"負けが消えた {len(gone)}: {', '.join(gone)}")
print(f"残る負け {len(still)}: {', '.join(still)}")
print(f"負けの側で、秒そのものでまだ HiGHS より遅い {len(slower)}: {', '.join(slower)}")
