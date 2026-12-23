"""段 2 (木を使う 29 問 × off・rk × 種 3・4、300 秒、版 b1fc542aa6) の表: python analysis/rowkeep_20261222/s2_sum.py
1T は res_s2_t1_GGo5.jsonl (a、40 組) と res_s2_t1b_HJZ2.jsonl (b、18 組)、4T は res_s2_t4_HsTC.jsonl。
問題ごとに秒 (種 3 / 4、TL は 300 秒) と rk / off の (秒 + 10) の比、全体の組ごとの比の幾何平均・解けた数・目的値の食い違いを出す。"""
import json, math
from pathlib import Path
D = Path(__file__).resolve().parent
tol = lambda a, b: abs(a - b) <= 1e-6 * max(1.0, abs(a), abs(b))
for t, files in ((1, ["res_s2_t1_GGo5.jsonl", "res_s2_t1b_HJZ2.jsonl"]), (4, ["res_s2_t4_HsTC.jsonl"])):
    R = {}
    for f in files:
        if not (D / f).exists(): continue
        for l in (D / f).read_text().splitlines():
            if l.strip():
                e = json.loads(l); R[(e["problem"], e["cfg"][:-3], e["seed"])] = e["result"]
    probs = sorted({p for p, _, _ in R})
    print(f"\n## {t}T\n\n| 問題 | off 秒 (種 3 / 4) | rk 秒 | rk / off |\n|---|---|---|---|")
    rat, sol, bad, nn = [], {"off": 0, "rk": 0}, [], 0
    for p in probs:
        ss = [s for s in (3, 4) if (p, "off", s) in R and (p, "rk", s) in R]
        if not ss: continue
        c = lambda a: " / ".join("TL" if R[(p, a, s)]["status"] == "time_limit" else f"{R[(p, a, s)]['time']:.1f}" for s in ss)
        r = [(min(R[(p, "rk", s)]["time"], 300) + 10) / (min(R[(p, "off", s)]["time"], 300) + 10) for s in ss]
        rat += r; nn += len(ss)
        for s in ss:
            for a in ("off", "rk"):
                sol[a] += R[(p, a, s)]["status"] in ("optimal", "infeasible")
            o, k = R[(p, "off", s)], R[(p, "rk", s)]
            if o["status"] == "optimal" and k["status"] == "optimal" and not tol(o["objective"], k["objective"]):
                bad.append((p, s, o["objective"], k["objective"]))
        g = math.exp(sum(math.log(x) for x in r) / len(r))
        print(f"| {p} | {c('off')} | {c('rk')} | {g:.2f} |")
    if rat:
        print(f"\n- {t}T: {nn} 組、rk / off の (秒 + 10) の比の幾何平均 {math.exp(sum(math.log(x) for x in rat) / len(rat)):.3f}、"
              f"解けた数 off {sol['off']}・rk {sol['rk']}、目的値の食い違い {bad if bad else 'なし'}")
        print(f"- 比 > 1.10 (rk が遅い) {sum(x > 1.10 for x in rat)} 組、比 < 0.91 (rk が速い) {sum(x < 1 / 1.10 for x in rat)} 組")
