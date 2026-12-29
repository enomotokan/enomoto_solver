"""「根のループの終わり → 書き換えのカットの後」の下界 (経過の FLOWSPLIT: before the loop の行) を、種ごとに読んで表にする。引数: roots.sh の出力"""
import os, re, sys
D = os.path.dirname(os.path.abspath(__file__)); opt = {}
for l in open(D + "/../../../scripts/miplib2017-v31.solu"):
    t = l.split()
    if len(t) > 2 and t[0] in ("=opt=", "=best="): opt[t[1]] = float(t[2])
R = {}
for f in sys.argv[1:]:
    for l in open(f):
        if "cuts off" in l: print("誤り?", l[:200])
        m = re.match(r"(\S+) s(\d) .*loop (\S+), root loop end (\S+) -> (\S+), (\d+) of (\d+) cuts.*?([\d.]+)s \+ LP ([\d.]+)s, at ([\d.]+)s", l)
        if m: R.setdefault(m[1], {})[int(m[2])] = [float(x) for x in m.groups()[2:]]
print("| 問題 | 最適 | ループの終わり (種ごと) | 書き換えの後 | 残りの縮み | 範囲が離れる | 足した秒 / 根の秒 |\n|---|---|---|---|---|---|---|")
L = []
for p, r in R.items():
    o = opt.get(p); a = [r[s][1] for s in sorted(r)]; b = [r[s][2] for s in sorted(r)]
    if o is None: continue
    sg = 1 if o >= a[0] else -1
    if any(sg * (v - o) > 1e-6 * (1 + abs(o)) for v in b): print("誤り?", p, b, o)
    sh = [(y - x) / (o - x) if abs(o - x) > 1e-6 * (1 + abs(o)) else 0 for x, y in zip(a, b)]
    sep = min(sg * v for v in b) > max(sg * v for v in a); f = lambda v: ", ".join(f"{x:.7g}" for x in v)
    L.append((min(sh), f"| {p} | {o:.8g} | {f(a)} | {f(b)} | {', '.join(f'{x:.1%}' for x in sh)} | {'はい' if sep else 'いいえ'} | {', '.join(f'{r[s][5] + r[s][6]:.1f}/{r[s][7]:.0f}' for s in sorted(r))} |", sep, len(a)))
L.sort(key=lambda t: -t[0]); print("\n".join(t[1] for t in L))
print("「カット後も伸びた」(どの種でも 5% 以上、範囲が離れる):", [t[1].split("|")[1].strip() for t in L if t[0] >= .05 and t[2] and t[3] >= 3])
