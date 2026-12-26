"""perf.data を時刻の窓で切り、呼び出しの木を外から見て、割合の大きい枝だけ秒で出す (標本は CPU 時計、時刻はログの時計に合わせる)。
python3 win.py perf.data .so ずれ秒 始め 終わり [最小の割合 0.04] [深さ 400]   (ずれ秒 = perf の最初の標本からログの 0 秒まで)"""
import collections, glob, pickle, os, re, subprocess, sys
data, so = sys.argv[1], os.path.realpath(sys.argv[2]); off, a0, a1 = map(float, sys.argv[3:6]); MINF = float(sys.argv[6]) if len(sys.argv) > 6 else .04; DEP = int(sys.argv[7]) if len(sys.argv) > 7 else 400
PERF = sorted(glob.glob("/usr/lib/linux-tools/*/perf"))[-1]; pk = data + ".pkl"
if not os.path.exists(pk):
    D = next(int(m[2], 16) - int(m[1], 16) for l in subprocess.run(["readelf", "-lW", so], capture_output=True, text=True).stdout.splitlines() if (m := re.match(r"\s+LOAD\s+(0x\w+)\s+(0x\w+).* R E ", l)))
    out = subprocess.run([PERF, "script", "--no-demangle", "-i", data, "-F", "time,ip,sym,dso,dsoff"], capture_output=True, text=True).stdout; smp = []; ads = set()
    for b in out.split("\n\n"):
        L = b.strip().splitlines(); m = L and re.search(r"(\d+\.\d+):", L[0])
        if not m: continue
        c = []
        for l in L[1:]:
            q = re.match(r"\s*[0-9a-f]+\s+(.*?)\s+\(([^()]*?)(?:\+0x([0-9a-f]+))?\)$", l)
            if q and "_core" in q[2] and q[3]: x = int(q[3], 16) + D - (1 if c else 0); c.append(x); ads.add(x)
            elif q and not c: c.append("?" + q[1])
        smp.append((float(m[1]), c))
    ads = sorted(ads); r = subprocess.run(["addr2line", "-Cfie", so, "-a"], input="\n".join(map(hex, ads)) + "\n", capture_output=True, text=True).stdout; fn = {}
    for g in re.split(r"^0x", r, flags=re.M)[1:]:
        L = g.splitlines(); fn[int(L[0], 16)] = [(re.sub(r"_core::|::h[0-9a-f]{16}|<|>", "", L[i])[:90], re.sub(r".*/src/|\s*\(discr.*", "", L[i + 1])) for i in range(1, len(L) - 1, 2)]
    pickle.dump((smp, fn), open(pk, "wb"))
smp, fn = pickle.load(open(pk, "rb")); t0 = min(t for t, _ in smp); hz = 199.0
T = collections.Counter(); n = 0; own = collections.Counter()
for t, c in smp:
    if not a0 <= t - t0 - off < a1: continue
    n += 1; path = []; fr = []
    for a in reversed(c):
        fr += [(a, "")] if isinstance(a, str) else reversed(fn.get(a, []))
    for f, loc in fr:
        if not path or path[-1] != f: path.append(f)
    for i in range(1, len(path) + 1): T[tuple(path[:i])] += 1
    if path: own[path[-1]] += 1
print(f"標本 {n} = {n / hz:.1f} 秒")
def show(p, d, ind):
    ch = sorted(((v, k) for k, v in T.items() if len(k) == len(p) + 1 and k[:len(p)] == p and v >= MINF * n), reverse=True)
    for v, k in ch:
        same = len(ch) == 1 and v > .97 * T.get(p, n) and p
        if not same: print(f"{v / hz:7.1f} {'  ' * ind}{k[-1]}")
        if d < DEP: show(k, d + 1, ind if same else ind + 1)
show((), 0, 0); print("-- 自前"); [print(f"{v / hz:7.1f} {k}") for k, v in own.most_common(12)]
