"""集計: python3 agg.py root 置き場 (木の前の数え) | pre 置き場 (前処理の列挙の内訳) | tree 置き場 (木での働き)"""
import json, re, sys
from pathlib import Path
D = Path(__file__).resolve().parent
P = json.loads((D.parent / "rltcount_20261228/problems.json").read_text()); HARD = set(P["hard"]); ALL = set(P["all"])
HEAVY = ["ex9", "ex10", "physiciansched3-4", "neos-2746589-doon", "irish-electricity", "ns1760995"]
def load(d):
    r = {}
    for f in sorted((D / d).glob("*.txt")):
        t = f.read_text().splitlines()
        r[f.stem] = ([json.loads(s[9:]) for s in t if s.startswith("ENUMREL: ")], t[-1], next((json.loads(s) for s in t if s.startswith("{")), None))
    return r
def add(a, b):
    if isinstance(b, list): return [add(x, y) for x, y in zip(a, b)] if a else list(b)
    return (a or 0) + b
def tot(L):
    o = {}
    for q in L:
        for k, v in q.items():
            if isinstance(v, (int, float, list)) and not isinstance(v, bool): o[k] = add(o.get(k), v)
            elif isinstance(v, dict): o[k] = add(o.get(k), [v["cand"], v["rows"], v["secs"], v["bb"]])
    return o
med = lambda v: sorted(v)[len(v) // 2] if v else float("nan")
qs = lambda v: "/".join(str(sorted(v)[int(q * (len(v) - 1))]) for q in (0, .25, .5, .75, 1)) if v else "-"
def root(d):
    R = {n: tot([q for q in L if q["at"] == "root" and "rows" in q]) for n, (L, _, _) in load(d).items()}
    N = {n: q for n, q in R.items() if q}; print("問題", len(R), "木の前まで着いた", len(N), "列挙の対象の行あり", sum(q["rows"] > 0 for q in N.values()), "行の列挙を途中で止めた", [n for n, q in N.items() if q["done"] < q["keep"]])
    f = {"A 整数 新しい": lambda q: q["A"][1], "A 整数 新しくて固定": lambda q: q["A"][2], "A 整数 新しい (2 列の組を足しても)": lambda q: q["A"][3], "A 整数 新しい (両方真でも矛盾しない)": lambda q: q["A"][7], "A 連続 新しい": lambda q: q["A"][5], "A 連続 幅の 3 割以上": lambda q: q["A"][6],
         "Bi 行の中の等式": lambda q: q["Bi"][0], "Bi 新しい": lambda q: q["Bi"][1], "Bi 判定できない": lambda q: q["Bi"][2], "Bo 外の列 3 列以上": lambda q: q["Bo"][0], "Bo 新しい": lambda q: q["Bo"][1], "Bo 2 列 新しい": lambda q: q["Bo"][3], "Bo 判定できない": lambda q: q["Bo"][4],
         "C 極小の組": lambda q: q["C"][0], "C 行だけ": lambda q: q["C"][1], "C 伝播": lambda q: q["C"][2], "C 新しい": lambda q: q["C"][3],
         "組 全部": lambda q: q["P"][0], "組 行だけ": lambda q: q["P"][1], "組 片方の伝播": lambda q: q["P"][2], "組 両方で矛盾": lambda q: q["P"][3], "組 新しい": lambda q: q["P"][4], "組 片向き": lambda q: q["P"][5]}
    print(f"{'種類':<34} 問題(256) 18問  合計  出た問題での本数の 最小/四分位/最大")
    for k, g in f.items():
        v = {n: g(q) for n, q in N.items() if g(q) > 0}; print(f"{k:<34} {sum(n in ALL for n in v):>5} {sum(n in HARD for n in v):>5} {sum(v.values()):>10}  {qs(list(v.values()))}")
    print("手間 (列挙の伝播の手間に対する取り出しの倍率: A・C)", med([(q["xwork"][0]) / q["enum"][3] for q in N.values() if q["enum"][3]]), med([(q["xwork"][1]) / q["enum"][3] for q in N.values() if q["enum"][3]]), "合計", sum(q["xwork"][0] for q in N.values()) / sum(q["enum"][3] for q in N.values()), sum(q["xwork"][1] for q in N.values()) / sum(q["enum"][3] for q in N.values()))
    print("秒の合計 列挙", sum(q["enum_secs"] for q in N.values()), "A B C", [round(sum(q["xsecs"][i] for q in N.values()), 2) for i in range(3)])
    W = {n: q["wide"] for n, q in N.items() if "wide" in q}
    if W:
        # wide = [候補, 回した行, 秒, [伝播, 手間, 固定, 締め, 同値, 組, 新しい組, 打ち切り, [場合分けの要った締め, 同値]]]
        print("9〜20 本の行 (木の前): 対象あり", sum(w[1] > 0 for w in W.values()), "途中で止めた", sum(w[1] < w[0] for w in W.values()), "秒", round(sum(w[2] for w in W.values())))
        for k, g in {"固定": lambda b: b[2], "締め": lambda b: b[3], "締め 場合分けが要る": lambda b: b[8][0], "同値": lambda b: b[4], "同値 場合分けが要る": lambda b: b[8][1], "新しい組": lambda b: b[6]}.items():
            v = {n: g(w[3]) for n, w in W.items() if g(w[3])}; print(f"  {k}: {sum(n in ALL for n in v)} 問 (18 問中 {sum(n in HARD for n in v)}) 合計 {sum(v.values())}", v)
    print("新しい関係のある問題:"); g = lambda q: (q["A"][1], q["A"][7], q["Bi"][1], q["Bo"][1], q["C"][3], q["P"][4])
    for n, q in sorted(N.items(), key=lambda t: (t[0] not in HARD, -sum(g(t[1])))):
        if sum(g(q)): print(("*" if n in HARD else " "), n, "行", q["rows"], "A/真に新しい A/Bi/Bo/C/組", *g(q), "木の含意の表", q.get("tree_impl"))
def pre(d):
    R = {n: tot([q for q in L if q["at"] == "pre"]) for n, (L, _, _) in load(d).items()}; N = {n: q for n, q in R.items() if q}; tt = tot(N.values())
    def line(n, q):
        e = q["enum"]; b = q["E3"]
        if not e[0]: return
        print(f"{n:<34} 行 {q['rows']:>6} 列挙秒 {q['enum_secs']:8.2f} | E1 矛盾 {e[1]/e[0]:.3f} 手間 {e[4]/e[3]:.3f} | E2 引けた {q['E2'][1]}/{q['E2'][0]} 短い {q['E2'][2]/max(1,q['E2'][1]):.3f} 行だけ {q['E2'][3]/max(1,q['E2'][1]):.3f} 平均 {q['E2'][4]/max(1,q['E2'][1]):.2f}→{q['E2'][5]/max(1,q['E2'][1]):.2f}→{q['E2'][6]/max(1,q['E2'][1]):.2f} 節 {q['uniq'][0]} 他の行でも出た {q['uniq'][1]} 他の行に入る {q['uniq'][2]} 短い {q['uniq'][4]} 短く使える {q['uniq'][5]} 片向き {q['unit'][1]}/{q['unit'][0]} | E3 伝播 {sum(b[0][:2])/e[0]:.3f} (組も {sum(b[0])/e[0]:.3f}) 手間 {sum(b[1][:2])/e[3]:.3f} ({sum(b[1])/e[3]:.3f}) 締め {b[3]} 同値 {b[4]} (今 {q['tight']} {q['equiv']}) 足りない行 {q['E3_less']} | E4 伝播 {q['E4'][0]/e[0]:.3f} 葉 {q['E4'][2]/max(1,e[2]):.3f} 手間 {q['E4'][3]/e[3]:.3f} | E6 伝播 {q['E6'][0]/e[0]:.3f} 手間 {q['E6'][3]/e[3]:.3f} 違い {q['E6_diff']} | E5 組 {q['P'][0]} 行だけ {q['P'][1]} 新 {q['P'][3]}+{q['P'][4]} 秒 {q['pair_secs']:.3f}" + (f" | 9〜20 本 行 {q['wide'][1]}/{q['wide'][0]} 秒 {q['wide'][2]:.1f} 固定 {q['wide'][3][2]} 締め {q['wide'][3][3]} 同値 {q['wide'][3][4]} 新しい組 {q['wide'][3][6]} 打ち切り {q['wide'][3][7]}" if "wide" in q else ""))
    line("合計", tt)
    for n in HEAVY:
        if n in N: line(n, N[n])
    for k, g in {"E1 手間": lambda q: q["enum"][4] / q["enum"][3], "E3 手間 (締めと同値)": lambda q: sum(q["E3"][1][:2]) / q["enum"][3], "E4 手間": lambda q: q["E4"][3] / q["enum"][3], "E6 手間": lambda q: q["E6"][3] / q["enum"][3]}.items():
        print("問題ごとの分布", k, *(f"{x:.3f}" for x in map(lambda z: sorted(g(q) for q in N.values() if q["enum"][3])[int(z * (sum(1 for q in N.values() if q["enum"][3]) - 1))], (0, .1, .25, .5, .75, .9, 1))))
    print("新しい関係 (前処理の途中の列挙): A", sum(q["A"][1] > 0 for q in N.values()), "真に新しい A", sum(q["A"][7] > 0 for q in N.values()), "Bi", sum(q["Bi"][1] > 0 for q in N.values()), "Bo", sum(q["Bo"][1] > 0 for q in N.values()), "C", sum(q["C"][3] > 0 for q in N.values()), "組", sum(q["P"][4] > 0 for q in N.values()), "問 /", len(N))
    if "wide" in tt: print("9〜20 本の行: 固定が出た", [n for n, q in N.items() if q.get("wide") and q["wide"][3][2]], "同値", [n for n, q in N.items() if q.get("wide") and q["wide"][3][4]], "新しい組", sum(1 for q in N.values() if q.get("wide") and q["wide"][3][6]))
def tree(d):
    A = ["A", "As", "Bi", "Bo", "C", "P", "ABCP", "D", "all"]; eff = {a: [0, 0, []] for a in A}; nt = 0
    for n, (L, end, res) in load(d).items():
        t = [q for q in L if q["at"] in ("tree", "end")]
        if not t: continue
        # 成分に分かれた問題は、成分ごとの最後の行を足す
        last = [q for i, q in enumerate(t) if i + 1 == len(t) or t[i + 1]["seen"] < q["seen"] or q["at"] == "end"]
        q = tot(last)
        if not q["nodes"]: continue
        nt += 1; s = []
        for a in A:
            x, y = q[a][0] / max(1, q["free"]), q[a][1] / q["nodes"]
            if x >= .01 or y >= .01: eff[a][0] += n in ALL; eff[a][1] += n in HARD; eff[a][2].append(n)
            s.append(f"{a} {100*x:.2f}%/{100*y:.1f}%/{100*q[a][2]/q['nodes']:.0f}%")
        rf = [r for r in L if r["at"] == "rootfix"]
        print(("*" if n in HARD else " ") + n, "ノード", q["nodes"], "/", q["seen"], "自由", q["free"] // q["nodes"], "固定/矛盾/働いたノード:", ", ".join(s), "| 働いた関係", q["rel_fired"], "| 暫定解", q["inc"], "破れ", q["inc_bad"], "| 根の固定", [(r["ABCP"], r["D"]) for r in rf], "|", (res or {}).get("status"), end)
    print("木に入った", nt)
    for a in A: print(a, "効く問題", eff[a][0], "うち 18 問", eff[a][1], eff[a][2])
{"root": root, "pre": pre, "tree": tree}[sys.argv[1]](sys.argv[2])
