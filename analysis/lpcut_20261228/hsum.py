"""(2) の走の解探しの記録: python hsum.py <結果.jsonl>。根のカットの終わりの端数の割合・根の終わりの暫定解の勝ち負け・解探しの命中・RENS/RINS の固定の割合・根で固定できた列"""
import gzip, json, re, sys, tempfile
from pathlib import Path
from root import S
LPUSE = ("simple rounding", "ZI round", "rounding", "shifting", "int shifting", "binpack", "randomized rounding", "interior rounding", "root reduced cost", "LP face", "RENS", "RINS")
LOGS = Path(tempfile.gettempdir()) / "lpcut_q"


def digest(e):
    """ログの本体の区間だけを読む。成分に分けて解く小さい問題も同じ形の行を出すので、restart 0 の始まりで区切り、列の数が最も多い区間を本体とする
    (solve.py が jsonl に入れた inc・heur・end は成分の行も混ざるので使わない)"""
    ls = e.splitlines()
    st = [(i, int(m[1])) for i, l in enumerate(ls) if (m := re.match(r"MIP: SHRINK presolve end: restart 0, .* free columns \d+ of (\d+),", l))]
    if not st:
        return None
    j = max(range(len(st)), key=lambda k: st[k][1])
    i0 = st[j][0]
    while i0 and not ls[i0 - 1].startswith("MIP: LCG:") and i0 > st[j][0] - 5:  # 前の数行に、始めから持っていた解の行がある
        i0 -= 1
    ls = ls[i0:st[j + 1][0] - 4 if j + 1 < len(st) else None]
    z = next((i for i, l in enumerate(ls) if l.startswith("MIP: after root heuristics")), len(ls))
    inc = [[float(m[1]), float(m[3]), m[4]] for l in ls[:z] if (m := re.match(r"MIP: new incumbent (\S+) at node (\d+) \((\S+?)s\) \[(.*)\]", l)) and m[2] == "0"]
    x = "\n".join(ls[:z])
    h = {}
    for n, r in re.findall(r"MIP: root heuristic (.+?): (found|none)", x):
        c = h.setdefault(n, [0, 0])
        c[0] += r == "found"
        c[1] += 1
    ends = [json.loads(l[6:]) for l in ls if l.startswith('LPCUT {"end"')]
    # 根のやり直し (restart) の後の固定も見る: 本体の区間の SHRINK の行の最大
    fx = [int(v) for v in re.findall(r"root reduced-cost fixings (\d+)", "\n".join(ls))]
    return dict(inc=inc, heur=h, end=ends[0] if ends else None, ends=[[d["restarts"], d["fixed"], d["obj"], d["limit"]] for d in ends], shrink=max(fx, default=0),
                rens=[float(v) for v in re.findall(r"SUBFIX RENS try \d+: target \S+, fixing rate ([0-9.]+)", x)],
                rins=[float(v) for v in re.findall(r"RINS \(HiGHS fill\): fixing rate \S+ from agreeing columns, ([0-9.]+)", x)])


R = {}
out = open("heur.jsonl", "w")
for r in map(json.loads, open(sys.argv[1])):
    d = digest(gzip.open(LOGS / f"{r['p']}_{r['q']}_{r['s']}_{r['arm']}.log.gz", "rt").read())
    if d:
        R.setdefault((r["p"], r["q"], r["s"]), {})[r["arm"]] = d
        out.write(json.dumps({k: r[k] for k in ("p", "q", "s", "arm")} | d) + "\n")
arms = [a for a in ("n", "s", "a") if any(a in v for v in R.values())]
R = {k: v for k, v in R.items() if all(a in v for a in arms)}
mean = lambda x: sum(x) / len(x) if x else float("nan")


def rootinc(r):
    """節 0 で得た最良の暫定解 (値, 秒, 名前)。最小化の向き"""
    return min(r["inc"], key=lambda i: (i[0], i[1])) if r["inc"] else None


names = sorted({h for v in R.values() for r in v.values() for h in r["heur"]})
print("組", len(R), "/ 名前", names)
for a in arms:
    rs = [v[a] for v in R.values()]
    fr = [r["end"]["frac"] / r["end"]["free_int"] for r in rs if r["end"] and r["end"]["free_int"]]
    h = {k: [sum(r["heur"].get(k, [0, 0])[i] for r in rs) for i in (0, 1)] for k in names}
    g = lambda f: [sum(h[k][i] for k in names if f(k)) for i in (0, 1)]
    print(f"{a}: 端数の割合 {mean(fr):.4f} / LP を使う命中 {g(lambda k: k in LPUSE)} 使わない命中 {g(lambda k: k not in LPUSE)} / RENS {mean([x for r in rs for x in r['rens']]):.3f} ({sum(len(r['rens']) for r in rs)}) RINS {mean([x for r in rs for x in r['rins']]):.3f} ({sum(len(r['rins']) for r in rs)})")
    print("   ", {k: c for k, c in h.items() if c[0]})
for a in arms[1:]:
    c, w = {}, []
    for (p, q, s), v in sorted(R.items()):
        x, y = rootinc(v["n"]), rootinc(v[a])
        d = (y is not None) - (x is not None) if None in (x, y) else (x[0] > y[0] + 1e-6 * max(1, abs(x[0]))) - (y[0] > x[0] + 1e-6 * max(1, abs(x[0])))
        c.setdefault(p, []).append(d)
        e, f = v["n"]["end"], v[a]["end"]
        if d or (e and f and e["fixed"] != f["fixed"]):
            t = lambda z, e, g: (f"{z[0]:.8g} {z[1]:.1f}s {z[2]}" if z else "–") + (f" 端{e['frac']} 固{[f[1][0] for f in g]}" if e else "")
            w.append(f"  {'勝' if d > 0 else '負' if d < 0 else '同'} {p} {q or '×1'} 種{s} (最適 {S[p]:.8g}): {t(x, e, v['n']['ends'])} → {t(y, f, v[a]['ends'])}")
    for lab, z in (("全部", c), ("p200x1188c を除く", {k: x for k, x in c.items() if k != "p200x1188c"})):
        l = [d for x in z.values() for d in x]
        print(f"{a} 根の暫定解 {lab}: 組の勝ち {sum(d > 0 for d in l)} 負け {sum(d < 0 for d in l)} 同じ {l.count(0)}、問題の勝ち {sum(sum(x) > 0 for x in z.values())} 負け {sum(sum(x) < 0 for x in z.values())}")
    print("\n".join(w))
