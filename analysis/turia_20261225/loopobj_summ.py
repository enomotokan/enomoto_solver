"""数えの診断 (ENOMOTO_MIP_DIAG_LOOPOBJ) の集計。1 行 = 1 問 × スレッド数。

extra : ループの頭で、被約費用では固まらず目的の伝播でだけ固まる整数列の最大 (全体に対する割合も)
go    : 伝播も数えると再スタートの判定が初めて真になる時刻 (その時、今の判定は偽)
実    : その後に実際に再スタートした時刻 (- はその根で再スタートしていない)
"""
import glob, gzip, json, os, re, sys
D = os.path.dirname(os.path.abspath(__file__))
L = os.path.join(D, "../dynparam_20261223/logs")
P = re.compile(r"LOOPOBJ restart (\d+) round (\d+) t ([\d.]+) cutoff (\S+) (\w+): prop (\d+) rc (\d+) union (\d+) newly (\d+) of (\d+); "
               r"next (\S+) cost (\S+) share (\S+) -> (\S+) go (\w+) -> (\w+) \(([\d.]+)s\)")
R = re.compile(r"^MIP: restart (\d+) \(.*\(([\d.]+)s\)")
res = {(r["problem"], r["threads"]): r["result"] for r in map(json.loads, open(os.path.join(D, "res5.jsonl")))}
rows = []
for (p, th), r in res.items():
    f = f"{L}/loopobj{'4' if th == 4 else ''}_{p}_s1{'_t4' if th == 4 else ''}_ours.log.gz"
    x, rs = [], {}
    for l in gzip.open(f, "rt", errors="replace"):
        m = P.search(l)
        if m:
            x.append(m.groups())
        m = R.search(l)
        if m:
            rs[int(m[1])] = float(m[2])
    ex = max(((int(g[7]) - int(g[6]), int(g[9])) for g in x), default=(0, 1))
    gos = {}
    for g in x:
        if g[14] == "false" and g[15] == "true" and int(g[0]) not in gos:
            gos[int(g[0])] = float(g[2])
    # 再スタート k の根の後の再スタートの番号は k+1
    gg = [(k, t, rs.get(k + 1)) for k, t in sorted(gos.items())]
    hits = sum(1 for g in x if g[4] != "same")
    rows.append((th, p, r["time"], r["status"], len(x), hits, sum(float(g[16]) for g in x), ex[0], ex[0] / max(ex[1], 1), gg))
for th in (1, 4):
    q = [r for r in rows if r[0] == th]
    print(f"== {th}T: {len(q)} 問、診断の行がある {sum(1 for r in q if r[4])}、伝播でだけ固まる列がある {sum(1 for r in q if r[7] > 0)}、"
          f"うち 1% 以上 {sum(1 for r in q if r[8] >= .01)}、判定が早く真になる {sum(1 for r in q if r[9])}")
    print(f"   伝播の手間の合計 {sum(r[6] for r in q):.3f} 秒、最大の割合 {max(r[6] / r[2] for r in q) * 100:.3f}%")
    for r in sorted(q, key=lambda r: -r[8]):
        if r[7] > 0 or r[9]:
            s = "; ".join(f"根{k} go {t:.2f} 実 {a if a is not None else '-'}" for k, t, a in r[9])
            print(f"  {r[1]:26s} {r[2]:7.1f}秒 {r[3]:10s} 伝播 {r[5]:2d}回 {r[6]:.4f}秒  固まる列 {r[7]:6d} ({r[8] * 100:5.1f}%)  {s}")
