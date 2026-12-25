"""LCGBANK の 1 回の長さが、それまでの経過に比べて長い回をログから数える: python bankcount.py <ログ (.gz 可)...>
行の「LCG for U s … of E s」の E は回の始めの経過 (取り分の時計)。取り分は 1 以下なので U <= E で、U / E >= 0.5・U >= 0.5 秒の回を「長い回」と数える"""
import gzip, re, sys
from collections import defaultdict
R = re.compile(r"LCGBANK: q .*?LCG for ([\d.]+)s \(bank ([\d.]+)s\), hit (\w+);.*?LCG ([\d.]+)s of ([\d.]+)s \(([\d.]+)s\)")
E = re.compile(r"LCGBANK eff: share ([\d.]+) ")
n = runs = 0; big = []; dbl = []; tot = defaultdict(float)
for f in sys.argv[1:]:
    try: L = (gzip.open(f, "rt", errors="replace") if f.endswith(".gz") else open(f, errors="replace")).read().splitlines()
    except OSError: continue
    n += 1; last = 0.0
    for i, l in enumerate(L):
        m = R.search(l)
        if not m: continue
        u, b, h, lt, el, now = float(m[1]), float(m[2]), m[3] == "true", *map(float, m.groups()[3:]); runs += 1; tot["used"] += u; tot["miss"] += 0 if h else u
        # それまでに LCG が使った秒 (証拠の量) の 2 倍を越えて一度に使った回
        if u >= 0.5 and u > 1.01 * max(lt - u, 0.0): dbl.append((u, h))
        if u >= 0.5 and u >= 0.5 * el: big.append((f.split("/")[-1], round(el, 2), u, h)); tot["big"] += u; tot["bigmiss"] += 0 if h else u
print(f"ログ {n} 本、LCGBANK の回 {runs}、使った {tot['used']:.0f} 秒 (当たりなし {tot['miss']:.0f})")
print(f"1 回がそれまでの経過の半分以上 (0.5 秒以上) の回 {len(big)}、うち当たりなし {sum(not b[3] for b in big)}、ログ {len({b[0] for b in big})} 本、{tot['big']:.0f} 秒 (当たりなし {tot['bigmiss']:.0f})")
print(f"それまでに LCG が使った秒より長い (0.5 秒以上) 回 {len(dbl)}、うち当たりなし {sum(not h for _, h in dbl)}、{sum(u for u, _ in dbl):.0f} 秒 (当たりなし {sum(u for u, h in dbl if not h):.0f})")
for b in sorted(big, key=lambda b: -b[2])[:25]: print("  %-52s 前の経過 %7.2f  1 回 %7.2f  当たり %s" % b)
