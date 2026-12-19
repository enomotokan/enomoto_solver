"""PRBORD の計測のまとめ: TAGS="base s sdp" python summ.py res1t.jsonl → 標準出力。
問題ごと・印ごとに、プロービング (`MIP: probing: N of M binaries probed (...), F fixed, T bounds tightened, I implications (S s, ...)` の行を外側の求解の
全部の回で足したもの) の試した数・固定・締め付け・含意 (最後の回)・同値な組・秒と、全体の状態・秒を並べる。
「同じ手間で取れた量」の目安として、固定 + 締め付け の和と、試し 1 回あたりの (固定 + 締め付け) も出す。"""
import json, math, os, re, sys
TAGS = os.environ.get("TAGS", "base s sdp").split()
PAT = re.compile(r"MIP: probing: (\d+) of (\d+) binaries probed \((\d+) passes\), (\d+) fixed, (\d+) bounds tightened, (\d+) implications \(([\d.]+)s")
EQ = re.compile(r"MIP: probing: (\d+) equivalent binary pairs")
rows = {}
for f in sys.argv[1:]:
    for l in open(f):
        r = json.loads(l)
        rows[(r["problem"], r["tag"])] = r


def stat(r):
    pr = fx = tg = sec = eq = 0
    imp = 0
    for k in r.get("keep", []):
        m = PAT.search(k)
        if m:
            pr += int(m.group(1)); fx += int(m.group(4)); tg += int(m.group(5)); imp = int(m.group(6)); sec += float(m.group(7))
        m = EQ.search(k)
        if m:
            eq += int(m.group(1))
    res = r["result"]
    return dict(pr=pr, fx=fx, tg=tg, imp=imp, sec=sec, eq=eq, st=res.get("status"), t=res.get("time") or r["tl"])


probs = sorted({p for p, _ in rows})
hdr = f"{'問題':24s}" + "".join(f" | {t:>4s} 試 固定 締め 組 秒(prb) 状態 秒" for t in TAGS)
print(hdr)
agg = {t: [] for t in TAGS}
for p in probs:
    line = f"{p:24s}"
    for t in TAGS:
        r = rows.get((p, t))
        if r is None:
            line += " | -"
            continue
        s = stat(r)
        agg[t].append((p, s))
        line += f" | {s['pr']:6d} {s['fx']:5d} {s['tg']:4d} {s['eq']:3d} {s['sec']:6.2f} {str(s['st'])[:4]:>4s} {s['t']:5.1f}"
    print(line)
print()


def sgm(xs, sh=1.0):
    return math.exp(sum(math.log(x + sh) for x in xs) / len(xs)) - sh if xs else float("nan")


common = set.intersection(*[{p for p, _ in agg[t]} for t in TAGS]) if all(agg.values()) else set()
for t in TAGS:
    xs = [s for p, s in agg[t] if p in common]
    tot = lambda k: sum(s[k] for s in xs)
    print(f"{t}: 問題 {len(xs)} 解けた {sum(1 for s in xs if s['st'] == 'optimal')} 全体の秒 SGM(1) {sgm([s['t'] for s in xs]):.2f} "
          f"プロービング: 試し {tot('pr')} 固定 {tot('fx')} 締め {tot('tg')} 同値な組 {tot('eq')} 秒の和 {tot('sec'):.1f} (SGM(0.1) {sgm([s['sec'] for s in xs], 0.1):.3f})")
base = TAGS[0]
for t in TAGS[1:]:
    diff = []
    for p in sorted(common):
        a = next(s for q, s in agg[base] if q == p)
        b = next(s for q, s in agg[t] if q == p)
        da, db = a["fx"] + a["tg"] + a["eq"], b["fx"] + b["tg"] + b["eq"]
        if da != db:
            diff.append((p, da, db, round(a["t"], 1), round(b["t"], 1)))
    print(f"{t} と {base} で (固定 + 締め + 組) が違う問題 (問題, {base}, {t}, 秒 {base}, 秒 {t}):", diff)
