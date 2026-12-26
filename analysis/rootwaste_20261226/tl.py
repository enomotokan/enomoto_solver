"""perf.data の標本を時刻の区切り (既定 10 秒) ごとに、鎖の中の目印の関数で数える。python3 tl.py 問題 [区切り秒]
目印: 鎖の中で下の MARK の語を含む src/ の関数のうち一番外のもの (無ければ「他」)"""
import collections, glob, os, re, subprocess, sys
from pathlib import Path
PERF = sorted(glob.glob("/usr/lib/linux-tools*/perf"))[-1]
P = sys.argv[1]; B = float(sys.argv[2]) if len(sys.argv) > 2 else 10.0
data = f"{os.environ['PERFDIR']}/{P}_1t.data"
SO = next(Path(os.environ["SODIR"]).glob("_core*.so")).resolve()
DELTA = next(int(m[2], 16) - int(m[1], 16) for l in subprocess.run(["readelf", "-lW", str(SO)], capture_output=True, text=True).stdout.splitlines() if (m := re.match(r"\s+LOAD\s+(0x\w+)\s+(0x\w+).* R E ", l)))
out = subprocess.run([PERF, "script", "--no-demangle", "-i", data, "-F", "time,ip,sym,dso,dsoff"], capture_output=True, text=True).stdout
MARK = ["presolve_mip", "probe_replace", "prelcg", "root_cut_loop", "seq_scale_race", "solve_root", "root_lp", "probe_cut_mode", "lp_probe_cutoff", "select_branch", "feasibility_pump", "subfix", "dive", "run_under", "heur", "Solver>::run", "fj"]
smp = []; ads = set()
for blk in out.split("\n\n"):
    L = blk.strip().splitlines()
    if not L: continue
    m = re.search(r"(\d+\.\d+):", L[0])
    if not m: continue
    t = float(m[1]); c = []
    for l in L[1:]:
        mm = re.match(r"\s*[0-9a-f]+\s+.*\(([^()]*?)(?:\+0x([0-9a-f]+))?\)$", l)
        if mm and "_core" in mm[1] and mm[2]: a = int(mm[2], 16) + DELTA - (1 if c else 0); c.append(a); ads.add(a)
    smp.append((t, c))
ads = sorted(ads)
r = subprocess.run(["llvm-symbolizer", "--obj=" + str(SO), "--inlines", "--demangle", "--no-inline-loc" if False else "--functions=linkage"], input="\n".join(hex(a) for a in ads) + "\n", capture_output=True, text=True).stdout
r = subprocess.run(["llvm-symbolizer", "--obj=" + str(SO), "--inlines", "--demangle"], input="\n".join(hex(a) for a in ads) + "\n", capture_output=True, text=True).stdout
fn = {}
for a, g in zip(ads, r.split("\n\n")):
    L = g.strip().splitlines(); fn[a] = [L[i] for i in range(0, len(L) - 1, 2)]
t0 = min(t for t, _ in smp); bk = collections.defaultdict(collections.Counter)
for t, c in smp:
    k = "他"
    for a in reversed(c):
        hit = next((mk for f in fn.get(a, []) for mk in MARK if mk in f), None)
        if hit: k = hit; break
    bk[int((t - t0) // B)][k] += 1
for b in sorted(bk):
    tot = sum(bk[b].values())
    print(f"{b*B:5.0f}s {tot:5d} " + ", ".join(f"{k} {100*n/tot:.0f}%" for k, n in bk[b].most_common(4)))
