"""根のカットの差を分ける: python rootsplit.py <ログの置き場> <札の頭> [T]。最初の根だけ。
- 当方: カットのループの終わりの下界と秒、止まった理由 (CUTSTOP の最初の行)、ラウンド、LP に残ったカット
- HiGHS: 同じ「根の LP の後の秒」の時点の下界 (= 同じ時間での強さの差) と、根の終わりの下界 (= 続けた分)
g の差 = [当方の終わり − HiGHS の同じ秒] (強さ) + [HiGHS の同じ秒 − HiGHS の根の終わり] (続けた分)"""
import json, re, sys
from pathlib import Path
import decomp as D, logparse as L
d, tag = Path(sys.argv[1]), sys.argv[2]; T = float(sys.argv[3]) if len(sys.argv) > 3 else 300
print("| 問題 | 止まった理由 | ラウンド | LP のカット | 根のLP s 当/H | ループの終わり s | g当 | gH 同じ秒 | gH 根の終わり (s) | 強さ | 続けた分 |")
for f in sorted(d.glob(f"{tag}*_ours.log.gz")):
    p = f.name[len(tag):-len("_ours.log.gz")]; hf = d / f"{tag}{p}_highs.log.gz"
    if not hf.exists(): continue
    r = D.one(p, f, hf, T)
    txt = L._open(f).read(); m = re.search(r"CUTSTOP (\{.*\})", txt)
    if r["o"]["lp"] is None or not m:
        print(f"| {p} | カットなし | | | | | | | | | |"); continue
    c = json.loads(m.group(1)); m2 = re.search(r"cut loop done: \d+ cuts added, (\d+) in LP", txt)
    rl = [x for x in re.findall(r"MIP: root LP [-\d.e+]+ \((\d+) iters, (\d+\.\d+)s", txt) if x[0] != "0"]
    tl = float(rl[0][1]); te = c.get("t_end") or c.get("t") or None
    rr = [(float(b), float(a)) for a, b in re.findall(r"cut round \d+: \d+ cuts .*?obj ([-\d.e+]+) \((\d+\.\d+)s\)", txt.split("MIP: restart 1 ")[0])]
    te = rr[-1][0] if rr else tl
    opt = D.solu[p]["value"]; g = lambda b: abs(opt - b) / max(1, abs(opt))
    ev, ts, _, h = D.curve_highs(hf); lp = next((t for t, lb, st, n in ev if lb is not None), None)
    at = min((g(lb) for t, lb, st, n in ev if lb is not None and t <= lp + (te - tl)), default=None)
    go = r["o"]["lp"] - r["o"]["cut"]; gh = r["h"]["lp"] - r["h"]["cut"]
    print(f"| {p} | {c['reason']} | {c['rounds']}/{c['max_rounds']} | {m2.group(1) if m2 else ''} | {tl:.0f}/{lp:.0f} | {te:.0f} | {go:.4g} | {at:.4g} | {gh:.4g} ({r['h']['troot']:.0f}) | {go-at:.3g} | {at-gh:.3g} |")
