"""ROWSYMH 段 1 の数えの集計: python summ1.py 結果.jsonl [...]
- 腕ごと (def・cx・rt) に、元の問題と前処理の後で、行だけの群 G_row が目的込みの群 G より大きい問題 (動く列が多い) の数と、その形。
- 推論の段の締めを G・G_row の軌道で閉じたら増える境界 (quick_probe・probe は行だけから出る締め、lpprobe は打ち切り値に頼りうるので別)。
- 最初の暫定解の改善の幅: 前処理の後の空間 (G_row) と元の空間 (元の G_row)、改善した元の空間の解が前処理の後に戻せるか。
- cx・rt を def と比べた、前処理の後の G_row の大きさ・改善の幅、前処理の縮み (行・列・非零) と根の下界。"""
import json, re, sys
from collections import defaultdict

rows = [json.loads(l) for f in sys.argv[1:] for l in open(f) if l.strip()]
by = {(r["p"], r["arm"]): r for r in rows}
arms = sorted({r["arm"] for r in rows}, key=lambda a: ["def", "cx", "rt"].index(a) if a in ["def", "cx", "rt"] else 9)
print("行", len(rows), "版", sorted({r["commit"] for r in rows}), "crash", [r["p"] + "/" + r["arm"] for r in rows if r["status"] not in ("optimal", "infeasible", "time_limit")])

GRP = re.compile(r"(\d+) generators, (\d+) moved columns, (\d+) orbits \(largest (\d+)\), (\d+) full orbitopes on (\d+) columns \[([^\]]*)\]")


def groups(r, what):
    """`what` = original / presolved: ((G), (G_row)) の (生成元, 動く列, 軌道, 最大, 塊, 塊の列, 形)"""
    for k in r["keep"]:
        if k.startswith(f"MIP: ROWSYMH {what}:"):
            m = GRP.findall(k)
            if len(m) == 2:
                return tuple(tuple(int(x) if i < 6 else x for i, x in enumerate(g)) for g in m)
    return None


def steps(r):
    out = {}
    for k in r["keep"]:
        if "presolve steps closed" in k:
            for name, calls, t, g, gr in re.findall(r"(\w+): calls (\d+) tightened (\d+) added by G (\d+) by G_row (\d+)", k):
                out[name] = (int(t), int(g), int(gr))
    return out


IMP = re.compile(r"presolved z (\S+) G (\S+) G_row (\S+) \(blocks (\d+) by assignment, generators (\d+) greedy, feasible (\w+)\); original z (\S+) \(feasible (\w+)\) G_row (\S+) \(blocks (\d+), generators (\d+)\), maps back to the presolved problem (\w+)")


def imp(r):
    for k in r["keep"]:
        m = IMP.search(k)
        if m:
            g = m.groups()
            return {"z": float(g[0]), "dG": float(g[1]), "dR": float(g[2]), "blocks": int(g[3]), "greedy": int(g[4]), "feas": g[5] == "true",
                    "zo": float(g[6]), "feaso": g[7] == "true", "dRo": float(g[8]), "blockso": int(g[9]), "greedyo": int(g[10]), "back": g[11] == "true"}
    return None


def pre(r):
    for k in r["keep"]:
        m = re.search(r"rows (\d+) -> (\d+), free columns (\d+) -> (\d+), nonzeros (\d+) -> (\d+)", k)
        if m:
            return tuple(int(x) for x in m.groups())
    return None


rel = lambda d, z: d / max(1.0, abs(z))
for arm in arms:
    rs = [r for (p, a), r in sorted(by.items()) if a == arm]
    print(f"\n=== 腕 {arm}: {len(rs)} 問")
    for what in ("original", "presolved"):
        big, shapes = [], []
        for r in rs:
            g = groups(r, what)
            if g and g[1][1] > g[0][1]:
                big.append(f"{r['p']} (G {g[0][0]} gens/{g[0][1]} cols/{g[0][4]} blocks → G_row {g[1][0]}/{g[1][1]}/{g[1][4]} [{g[1][6]}])")
        has_row = sum(1 for r in rs if (g := groups(r, what)) and g[1][0] > 0)
        print(f"{what}: G_row がある {has_row} 問、G_row が G より大きい (動く列が多い) {len(big)} 問")
        for b in big:
            print("   ", b)
    tot = defaultdict(lambda: [0, 0, 0])
    for r in rs:
        for name, (t, g, gr) in steps(r).items():
            tot[name][0] += t
            tot[name][1] += g
            tot[name][2] += gr
    print("推論の段の締めの閉包 (締めた / G で増える / G_row で増える):", ", ".join(f"{n} {v[0]}/{v[1]}/{v[2]}" for n, v in sorted(tot.items())))
    more = [r["p"] for r in rs if any(gr > g for (t, g, gr) in [v for n, v in steps(r).items() if n != "lpprobe"])]
    print(f"  quick_probe・probe で G_row が G より多く広げる問題 {len(more)}: {', '.join(more) or 'なし'}")
    ims = [(r["p"], imp(r)) for r in rs if imp(r)]
    pos = [(p, i) for p, i in ims if i["dR"] > 0]
    poso = [(p, i) for p, i in ims if i["dRo"] > 0]
    print(f"最初の暫定解: ある {len(ims)} 問。前処理の後で G_row で良くなる {len(pos)} 問、元の空間で良くなる {len(poso)} 問 (うち前処理の後に戻せる {sum(i['back'] for _, i in poso)})")
    print("   G で良くなる (あってはいけない):", [p for p, i in ims if i["dG"] > 0], " 入れ替えた解が実行不能:", [p for p, i in ims if not i["feas"]])
    for p, i in sorted(pos + [x for x in poso if x not in pos], key=lambda x: -rel(max(x[1]["dR"], x[1]["dRo"]), x[1]["z"])):
        print(f"   {p}: 前処理の後 z {i['z']:g} − {i['dR']:g} ({100 * rel(i['dR'], i['z']):.2f}%、塊 {i['blocks']}・貪欲 {i['greedy']})、元 z {i['zo']:g} − {i['dRo']:g} (塊 {i['blockso']}・貪欲 {i['greedyo']}、戻せる {i['back']})")
for arm in [a for a in arms if a != "def"]:
    print(f"\n=== {arm} と def の比べ")
    for p in sorted({p for (p, a) in by if a == arm}):
        a, b = by.get((p, "def")), by.get((p, arm))
        if not a or not b:
            continue
        ga, gb = groups(a, "presolved"), groups(b, "presolved")
        ia, ib = imp(a), imp(b)
        pa, pb = pre(a), pre(b)
        diffs = []
        if ga and gb and ga[1][:2] != gb[1][:2]:
            diffs.append(f"G_row {ga[1][0]}/{ga[1][1]} → {gb[1][0]}/{gb[1][1]}")
        if ga and gb and ga[0][:2] != gb[0][:2]:
            diffs.append(f"G {ga[0][0]}/{ga[0][1]} → {gb[0][0]}/{gb[0][1]}")
        if ia and ib and (ia["dR"] > 0 or ib["dR"] > 0) and ia["dR"] != ib["dR"]:
            diffs.append(f"改善 {ia['dR']:g} → {ib['dR']:g}")
        if pa and pb and pa != pb:
            diffs.append(f"前処理 (行 {pa[1]}→{pb[1]}、列 {pa[3]}→{pb[3]}、非零 {pa[5]}→{pb[5]})")
        if a.get("root_bound") is not None and b.get("root_bound") is not None and abs(a["root_bound"] - b["root_bound"]) > 1e-6 * max(1, abs(a["root_bound"])):
            diffs.append(f"根の下界 {a['root_bound']:.6g} → {b['root_bound']:.6g}")
        if diffs:
            print(f"   {p}: " + "; ".join(diffs))


# 診断 c: 目的で崩れる行の対称性の不等式 (腕 defc・cxc)
CUT = re.compile(r"tried (\d+) violated (\d+) \(max (\S+) sum (\S+) relative\), transposition inequalities (\d+); rounds (\d+) added (\d+); root LP (\S+) -> (\S+) \(gain (\S+?)(?:, of gap (\S+))?\)")
for arm in [a for a in arms if a.endswith("c") and a != "cx"] + [a for a in arms if a == "cxc"]:
    rs = [r for (p, a), r in sorted(by.items()) if a == arm]
    if not rs:
        continue
    print(f"\n=== 腕 {arm}: 目的で崩れる行の対称性の不等式")
    nv = 0
    for r in rs:
        for k in r["keep"]:
            m = CUT.search(k)
            if m and int(m.group(1)) > 0:
                g = m.groups()
                nv += int(g[1]) > 0
                print(f"   {r['p']}: 試した {g[0]} 破れる {g[1]} (最大 {float(g[2]):.2e}・和 {float(g[3]):.2e})、互換の不等式 {g[4]}、周 {g[5]} 足した {g[6]}、根の LP {float(g[7]):.6g} → {float(g[8]):.6g} (伸び {float(g[9]):.3g}{'、ギャップの ' + g[10] if g[10] else ''})")
    print(f"  破れる τ がある問題 {nv}")
