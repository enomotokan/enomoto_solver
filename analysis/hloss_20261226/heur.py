"""最適 (または 0.1% 以内) の解を何秒・何ノード目に・どの探し方が見つけたか (HEAD5 12-26 16:55 の依頼)。python3 heur.py
当方: 「new incumbent V at node N (t) [探し方]」を読む (sub-MIP の中の行は除く)。t は段ごとに 0 から数え直すので通しの秒に直す:
  最後の段の始まり = TRSTAT の outer − solve。それより前の段 k の始まりは、後ろの段の「restart j (…) (t)」の秒を引いて求める (再スタート後の前処理の秒は前の段に入るので、少し早めに出る近似)。
  手間の割合 = 最後の TICKS 行の heur / total (段ごと)。
HiGHS: 進み具合の表の行で BestSol が初めて 0.1% 以内になった行の Src・ノード (Proc.)・秒。"""
import gzip, json, re, sys
from pathlib import Path
D = Path(__file__).resolve().parent
OPT = {"neos-911970": 54.76, "neos-860300": 3201.0, "qap10": 340.0, "neos-4413714-turia": 45.37016702, "neos-1456979": 176.0}
ok = lambda v, o: v <= o + 1e-3 * max(1.0, abs(o))
def ours(T):
    L = [l for l in T.splitlines() if "sub-MIP" not in l]
    st, ev, rst, ticks = 0, [], [], []
    tr = None
    for l in L:
        m = re.match(r"MIP: new incumbent (\S+) at node (\d+) \(([\d.]+)s\) \[(.*)\]$", l)
        if m: ev.append((st, float(m[1]), int(m[2]), float(m[3]), m[4]))
        m = re.match(r"MIP: restart (\d+) \(.*\(([\d.]+)s\)$", l)
        if m: rst.append(float(m[2])); st += 1
        m = re.match(r"TRSTAT: tree start outer ([\d.]+) solve ([\d.]+)", l)
        if m: tr = float(m[1]) - float(m[2])
        m = re.match(r"MIP: TICKS cpu \S+ total (\d+) .* heur (\d+)", l)
        if m: ticks.append((int(m[2]), int(m[1])))
    off = [0.0] * (st + 1)
    if tr is not None:
        off[st] = tr
        for k in range(st - 1, -1, -1): off[k] = off[k + 1] - rst[k]
    ev = [(s, v, n, t + off[s], src) for s, v, n, t, src in ev]
    return ev, st, (sum(a for a, b in ticks) / max(1, sum(b for a, b in ticks)) if ticks else None)
def highs(T):
    ev = []
    for l in T.splitlines():
        m = re.match(r"^ ([A-Za-z]) +(\d+)k? +\d+k? +\d+k? +[\d.]+% +\S+ +(\S+) .* ([\d.]+)s$", l)
        if m:
            try: ev.append((0, float(m[3]), int(m[2]), float(m[4]), m[1]))
            except ValueError: pass
    return ev
rows = []
for f in ["res.jsonl", "res_heur.jsonl"]:
    if not (D / f).exists(): continue
    for r in map(json.loads, open(D / f)):
        p = r["problem"]
        if p not in OPT: continue
        T = gzip.open(D / "logs" / f"a_{p}_s{r['seed']}_{r['solver']}.log.gz", "rt", errors="replace").read()
        if r["solver"] == "ours": ev, nst, hs = ours(T)
        else: ev, nst, hs = highs(T), T.count("Model after restart"), None
        hit = next((e for e in ev if ok(e[1], OPT[p])), None)
        res = r["result"]; tot = f"{res['time']:.1f}" if res["status"].lower()[:3] == "opt" else f">{res['time']:.0f}"
        rows.append((p, r["seed"], r["solver"], tot, res["nodes"], nst, hit, hs, ev[-1][1] if ev else None))
rows.sort(key=lambda x: (list(OPT).index(x[0]), x[1], x[2] != "ours"))
print("| 問題 | 種 | ソルバー | 全体 (秒) | ノード | 再スタート | 0.1% 以内の解: 秒 | 段 | ノード | 探し方 | 解探しの ticks の割合 |\n|" + "---|" * 11)
for p, s, so, tot, nd, nst, hit, hs, last in rows:
    h = f"{hit[3]:.1f} | {hit[0]} | {hit[2]} | {hit[4]}" if hit else f"— (最後 {last}) | | |"
    print(f"| {p} | {s} | {so} | {tot} | {nd} | {nst} | {h} | {'' if hs is None else f'{100*hs:.1f}%'} |")
