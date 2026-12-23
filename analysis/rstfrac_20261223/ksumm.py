"""RSTFRAC の診断の集計: 判定ごとにガード K の 2 つの条件 (固定: newly ≥ max(0.05 × free0, 1)、カット: tcuts ≥ max(50, 0.1 × m)) を分けて見る。
    python3 analysis/rstfrac_20261223/ksumm.py ログ...
K が止めた判定 (両方とも届かない) について、固定・カットそれぞれの届き具合 (比) と、通していれば得だったかの机上の見込み
(得 = 縮みの見込み × 残りの木の見込み。縮みの見込みは newly / free0、残りは est_left。手間は根の秒 root) を出す。"""
import sys
sys.path.insert(0, __file__.rsplit("/", 1)[0])
from parse import parse  # noqa: E402

for p in sys.argv[1:]:
    r = parse(p)
    if not r["dues"]:
        continue
    name = p.split("/")[-1].replace(".log.gz", "")
    rows = []
    for d in r["dues"]:
        fmin = max(0.05 * d["free0"], 1.0); kc = max(50.0, 0.1 * d["m"])
        fok, cok = d["newly"] >= fmin, d["tcuts"] >= kc
        gain = d["newly"] / max(d["free0"], 1) * (d["est_left"] if d["est_left"] is not None else float("nan"))
        rows.append((d, fmin, kc, fok, cok, gain))
    nK = sum(d["guard"] == "stop K" for d, *_ in rows)
    print(f"{name}: due {len(rows)}, K {nK}, pass {sum(d['guard']=='pass' for d,*_ in rows)}, other {len(rows)-nK-sum(d['guard']=='pass' for d,*_ in rows)}")
    # K を通った (固定かカットのどちらかが届いた) 判定のうち、どちらで通ったか
    via = {"fix": 0, "cut": 0, "both": 0}
    for d, fmin, kc, fok, cok, g in rows:
        if d["guard"] != "stop K" and (fok or cok):
            via["both" if fok and cok else "fix" if fok else "cut"] += 1
    print(f"   K を抜けた判定の通り道 {via}")
    ks = [x for x in rows if x[0]["guard"] == "stop K"]
    for d, fmin, kc, fok, cok, g in ks[:3] + (ks[-1:] if len(ks) > 3 else []):
        print(f"   K: tree {d['tree']:.0f} q {d['q']:.3f} 固定 {d['newly']}/{fmin:.1f} ({d['newly']/fmin:.2f}) カット {d['tcuts']}/{kc:.0f} ({d['tcuts']/kc:.2f}) "
              f"est_left {d['est_left']:.1f} root {d['root']:.1f} 得の見込み {g:.1f} {'>' if g > d['root'] else '<='} 手間")
    nwin = sum(g > d["root"] for d, fmin, kc, fok, cok, g in ks)
    if ks:
        print(f"   K が止めた {len(ks)} 回のうち、得の見込み > 根の秒: {nwin} 回、固定の比の最大 {max(d['newly']/fmin for d,fmin,*_ in ks):.2f}、カットの比の最大 {max(d['tcuts']/kc for d,fmin,kc,*_ in ks):.2f}")
    for e in r["restarts"]:
        print(f"   再スタート t {e['t']:.1f} 固定 {e['newly']} 縮み {e.get('shrink')} 手間 {e.get('cost')} 速さ 前 {e.get('speed_before')} 後 {e.get('speed_after')}")
