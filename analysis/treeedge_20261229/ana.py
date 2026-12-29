"""TREEEDGE の集計: python3 ana.py 結果.jsonl 秒 [組 (eff・harm・名前)] — 入/切の (秒 + 10) の比の相乗平均、解けた数、食い違い (q2 は q1 の重複なので除く)"""
import collections, json, math, sys
tl = float(sys.argv[2]); R = collections.defaultdict(dict)
P = {"eff": "atlanta-ip bnatt500 brazil3 mzzv11 neos-3216931-puriri neos-5195221-niemur net12 ns1830653 p0201 peg-solitaire-a3 rd-rplusc-21 rocII-5-11 traininstance2 wachplan".split(), "harm": ["bnatt400", "bnatt500", "chromaticindex512-7"]}
want = {n for a in sys.argv[3:] for n in P.get(a, [a])}
for s in open(sys.argv[1]):
    d = json.loads(s)
    if d["perm"] == "q2": continue  # q1 の重複 (README 4 節)
    if not want or d["problem"] in want: R[d["problem"], d["perm"], d["seed"]][d["arm"]] = d
ok = lambda d: d["status"] in ("optimal", "infeasible"); t = lambda d: d["time"] if ok(d) else tl
by = collections.defaultdict(list); n = [0, 0]; lost = []; won = []; bad = []
for k, a in sorted(R.items()):
    if len(a) < 2: continue
    x, y = a["off"], a["on"]; g = math.log((t(y) + 10) / (t(x) + 10)); by[k[0]].append((g, k, x, y)); n[0] += ok(x); n[1] += ok(y)
    if ok(x) and not ok(y): lost.append(k)
    if ok(y) and not ok(x): won.append(k)
    if ok(x) and ok(y) and (x["status"] != y["status"] or (x["objective"] is not None and abs(x["objective"] - y["objective"]) > 2e-4 * (1 + abs(x["objective"])))) or x["panic"] or y["panic"]: bad.append(k)
for p, L in by.items(): print(f"{p:26} 比 {math.exp(sum(q[0] for q in L) / len(L)):.3f} ", "  ".join(f"{q[1][1]}/{q[1][2]}: {t(q[2]):.0f}{'' if ok(q[2]) else '*'}→{t(q[3]):.0f}{'' if ok(q[3]) else '*'} ({q[2].get('nodes')}→{q[3].get('nodes')})" for q in L))
L = [q[0] for v in by.values() for q in v]
if L: print(f"全体の比 {math.exp(sum(L) / len(L)):.3f} ({len(L)} 組)、解けた数 切 {n[0]}・入 {n[1]}、入で落ちた {lost}、入で新しく解けた {won}、食い違い・panic {bad}")
