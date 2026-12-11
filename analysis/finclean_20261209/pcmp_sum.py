"""res_p.jsonl (pcmp.py) をまとめる: python pcmp_sum.py [ファイル]
- 設定ごとに解けた数・ずらし幾何平均 (両方最適の問題、+1 秒)・食い違い (目的値)。
- F: 仕上げの片付けで固定した列・畳んだ行・消した行・締めた係数・正規化した行 (外側の最初の求解の行)、根の下界の変化 (off との比べ)。
- G: 見たカット・締めたカット・締めた係数 (プール)・差し替えた LP の行・締めた係数 (LP)・効いていて飛ばした行 (最後の行の累計)、根の下界の変化。"""
import json, math, re, sys
from pathlib import Path
D = Path(__file__).resolve().parent
f = Path(sys.argv[1]) if len(sys.argv) > 1 else D / "res_p.jsonl"
R = {}
for l in f.read_text().splitlines():
    if l.strip():
        r = json.loads(l); R[(r["problem"], r["cfg"], r["threads"], r["seed"])] = r
cfgs = sorted({k[1] for k in R}, key=lambda c: ["off", "F", "G", "FG"].index(c))
keys = sorted({(k[0], k[2], k[3]) for k in R})
def st(r): return r["result"].get("status")
def tm(r): return r["result"].get("time") or r["wall"]
for th in sorted({k[1] for k in keys}):
    ks = [k for k in keys if k[1] == th]
    print(f"== {th}T  {len(ks)} 組")
    for c in cfgs:
        rows = [R.get((p, c, th, s)) for p, _, s in ks]
        rows = [r for r in rows if r]
        print(f"  {c:3s} 回 {len(rows)} 解けた {sum(st(r) == 'optimal' for r in rows)} crash {sum(st(r) not in ('optimal', 'time_limit', 'infeasible') for r in rows)}")
    for c in cfgs[1:]:
        both = [(R[(p, 'off', th, s)], R[(p, c, th, s)]) for p, _, s in ks if (p, 'off', th, s) in R and (p, c, th, s) in R]
        opt = [(a, b) for a, b in both if st(a) == st(b) == "optimal"]
        if opt:
            g = math.exp(sum(math.log((tm(b) + 1) / (tm(a) + 1)) for a, b in opt) / len(opt))
            print(f"  {c} / off: 両方最適 {len(opt)} 問、ずらし幾何平均比 {g:.3f}")
        for a, b in both:
            oa, ob = a["result"].get("objective"), b["result"].get("objective")
            if st(a) == st(b) == "optimal" and oa is not None and ob is not None and abs(oa - ob) > 1e-6 * max(1, abs(oa)):
                print(f"    食い違い {a['problem']}: off {oa} / {c} {ob}")
            if st(a) != st(b):
                print(f"    状態の違い {a['problem']}: off {st(a)} {tm(a):.1f} / {c} {st(b)} {tm(b):.1f}")
            elif st(a) == "optimal" and abs(tm(a) - tm(b)) > max(2.0, 0.3 * tm(a)):
                print(f"    時間の違い {a['problem']}: off {tm(a):.1f} / {c} {tm(b):.1f} (ノード {a['result'].get('nodes')} / {b['result'].get('nodes')})")
    # 診断の数え
    for c in [x for x in cfgs if x != "off"]:
        tot = [0] * 5; probs = []
        gt = [0] * 8; gprobs = []
        for p, _, s in ks:
            r = R.get((p, c, th, s))
            if not r: continue
            fl = [l for l in r.get("diag", []) if l.startswith("MIP: FINCLEAN:")]
            if fl:
                m = re.search(r"fixed (\d+) columns, folded fixed columns out of (\d+) rows, dropped (\d+) rows, tightened (\d+) coefficients, normalized (\d+) rows", fl[0])
                v = [int(x) for x in m.groups()]
                if any(v):
                    probs.append((p, v))
                tot = [a + b for a, b in zip(tot, v)]
            gl = [l for l in r.get("diag", []) if l.startswith("MIP: GCUTTIGHT")]
            if gl:
                m = re.search(r"totals \[([0-9, ]+)\]", gl[-1])
                v = [int(x) for x in m.group(1).split(",")]
                if any(v[2:]):
                    gprobs.append((p, v))
                gt = [a + b for a, b in zip(gt, v)]
            ro = R.get((p, "off", th, s))
            if ro and (fl or gl):
                a, b = ro["result"].get("root_bound"), r["result"].get("root_bound")
                if a is not None and b is not None and abs(a - b) > 1e-6 * max(1, abs(a)):
                    print(f"    {c} 根の下界の変化 {p}: off {a:.6g} -> {b:.6g}")
        if any(tot):
            print(f"  {c} FINCLEAN (外側の最初の求解): 固定 {tot[0]} 畳んだ行 {tot[1]} 消した行 {tot[2]} 締めた係数 {tot[3]} 正規化 {tot[4]}、変えた問題 {len(probs)}: " + ", ".join(f"{p}{v}" for p, v in probs))
        if any(gt):
            print(f"  {c} GCUTTIGHT 累計 [呼んだ, 見たカット, 締めたカット, 係数, LP 行, LP 係数, 飛ばした行, 重複]: {gt}、締めた問題 {len(gprobs)}: " + ", ".join(f"{p}{v[2:6]}" for p, v in gprobs))
