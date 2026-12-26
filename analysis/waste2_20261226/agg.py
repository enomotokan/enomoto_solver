"""perf.data を呼び出し元でまとめる。python3 agg.py 問題 [上位の数]
- 自前: 鎖の一番内側の src/ の関数 (関数ごと、行はまとめる)
- 呼び元: 鎖の中で一番内側の src/mip/ の関数 (LP や LU の中なら、それを呼んだ MIP 側の関数)
- 段: 鎖の中の src/mip/ の関数を外から見て、下の表 STAGE に初めて当たったもの
環境: PERFDIR、SODIR (.so のある所)、SRCWT (行番号表の worktree の名前)"""
import collections, glob, json, os, re, subprocess, sys
from pathlib import Path
PERF = sorted(glob.glob("/usr/lib/linux-tools*/perf") + glob.glob("/usr/lib/linux-tools/*/perf"))[-1]
P = sys.argv[1]; N = int(sys.argv[2]) if len(sys.argv) > 2 else 25
data = f"{os.environ['PERFDIR']}/{P}_1t.data"
SO = next(Path(os.environ["SODIR"]).glob("_core*.so")).resolve(); SRCWT = os.environ["SRCWT"]
DELTA = next(int(m[2], 16) - int(m[1], 16) for l in subprocess.run(["readelf", "-lW", str(SO)], capture_output=True, text=True).stdout.splitlines() if (m := re.match(r"\s+LOAD\s+(0x\w+)\s+(0x\w+).* R E ", l)))
out = subprocess.run([PERF, "script", "--no-demangle", "-i", data, "-F", "ip,sym,symoff,dso,dsoff"], capture_output=True, text=True).stdout
chains = collections.Counter()
for blk in out.split("\n\n"):
    c = []
    for l in blk.splitlines():
        m = re.match(r"\s*[0-9a-f]+\s+(.+?)(?:\+0x[0-9a-f]+)?\s+\(([^()]*?)(?:\+0x([0-9a-f]+))?\)$", l)
        if not m: continue
        if "_core" in m[2] and m[3]: c.append(int(m[3], 16) + DELTA - (1 if c else 0))
        else: c.append("?" + m[1])
    if c: chains[tuple(c)] += 1
ads = sorted({a for c in chains for a in c if isinstance(a, int)})
r = subprocess.run(["llvm-symbolizer", "--obj=" + str(SO), "--inlines", "--demangle"], input="\n".join(hex(a) for a in ads) + "\n", capture_output=True, text=True).stdout
fr = {}
for a, g in zip(ads, r.split("\n\n")):
    L = g.strip().splitlines(); fr[a] = [(L[i], re.sub(r" \(discrim.*", "", L[i + 1])) for i in range(0, len(L) - 1, 2)]
def short(fn):
    fn = re.sub(r"\.llvm\.\d+", "", fn); fn = re.sub(r"<_core::[a-z_:]*::([A-Za-z]+)>", r"\1", fn)
    return re.sub(r"_core::[a-z_]+::", "", fn)[:80]
own = collections.Counter(); caller = collections.Counter(); tot = sum(chains.values())
frames_all = []
for c, n in chains.items():
    fs = []; ln = []  # (file, fn) 内から外へ
    for a in c:
        if isinstance(a, str): continue
        for fn, loc in fr.get(a, []):
            m = re.search("/" + re.escape(SRCWT) + r"/(src/[^:]*):?(\d*)", loc)
            if m and not m[1].startswith(("src/lib.rs", "src/ticks")): fs.append((m[1], short(fn))); ln.append(m[2])
    o = fs[0] if fs else ("(外)", next((x[1:] for x in c if isinstance(x, str)), "?"))
    own[o] += n
    cm = next((f for f in fs if f[0].startswith("src/mip/")), ("-", "-"))
    caller[cm] += n
    frames_all.append(([(*f, l) for f, l in zip(fs, ln)], n))
print(P, "標本", tot)
print("== 自前 (一番内側の関数)")
for (f, g), n in own.most_common(N): print(f"{100*n/tot:5.1f}% {f:38} {g}")
print("== 呼び元 (一番内側の src/mip/ の関数)")
for (f, g), n in caller.most_common(N): print(f"{100*n/tot:5.1f}% {f:38} {g}")
json.dump({"total": tot, "chains": [[[list(x) for x in fs[:40]], n] for fs, n in frames_all]}, open(f"/home/user/perf_w2/{P}_chains.json", "w"), ensure_ascii=False)
