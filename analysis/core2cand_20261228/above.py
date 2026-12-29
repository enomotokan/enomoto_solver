"""役の下界が木の下界を越えていた割合と時期: python3 above.py ログ.gz ... (詳しい表示の行 `used .. tree .. bound ..` から)。
1 走 1 行: 木の下界が初めて出た秒、役が初めて木を越えた秒、行のうち越えていた時間の割合、終わりの役と木、使った秒。core2_lines.txt.gz は「名前<TAB>行」でも読む。"""
import collections, gzip, re, sys
from pathlib import Path
pat = re.compile(r"CORE2: ([\d.]+)s used ([\d.]+)s rests \d+ tree (\S+) bound (\S+) ")
runs = collections.defaultdict(list)
for f in sys.argv[1:]:
    for l in gzip.open(f, "rt", errors="replace"):
        if m := pat.search(l):
            pre = l[:m.start()].split("MIP:")[0].strip(" \t:"); n = Path(f).name.removesuffix(".log.gz") if "core2_lines" not in f else pre
            runs[n].append(tuple(float(x) for x in m.groups()))
out = []
for n, v in runs.items():
    w = [x for x in v if x[2] > -1e300]; ab = [x[3] > x[2] + 1e-6 * max(1, abs(x[2])) for x in w]
    tt = sum(b[0] - a[0] for a, b in zip(w, w[1:])); ta = sum(b[0] - a[0] for a, b, z in zip(w, w[1:], ab) if z)
    first = next((x for x, z in zip(w, ab) if z), None)
    late = any(z and not y for y, z in zip(ab, ab[1:]))
    out.append((n, w[0][0] if w else None, first[0] if first else None, ta / tt if tt else float(any(ab)), late, v[-1][3], v[-1][2], v[-1][1]))
for o in sorted(out, key=lambda o: -o[3]):
    print(f"{o[0]:60s} 木 {o[1]} 越え {o[2]} 割合 {o[3]:.2f} {'後から' if o[4] else ''} 役 {o[5]:.6g} 木 {o[6]:.6g} 使 {o[7]:.1f}")
