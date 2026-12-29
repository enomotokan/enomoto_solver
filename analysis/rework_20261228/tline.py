"""1 つのスレッド・1 つの関数の中で重い行を出す (perf cpu-clock、番地 → 行は addr2line の展開の内側から数えて最初の src/mip の行)。
python3 tline.py <版の python/> <出力の場所> <問題> <秒> <スレッド数> <スレッドの名前> <関数の一部,..> [行数 25]"""
import collections, glob, os, re, subprocess, sys
R = "/home/user/enomoto_solver"; PERF = sorted(glob.glob("/usr/lib/linux-tools/*/perf"))[-1]
P, O, p, TL, T, TH, FN = sys.argv[1:8]; N = int(sys.argv[8]) if len(sys.argv) > 8 else 25
SO = glob.glob(P + "/enomoto_solver/_core*.so")[0]; os.makedirs(O, exist_ok=True); D = f"{O}/{p}.data"
if not os.path.exists(D):
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}; env.update(OPENBLAS_NUM_THREADS="1", PYTHONHASHSEED="0", PYTHONPATH=P, ENOMOTO_T_MIP_SEED="1")
    subprocess.run([PERF, "record", "-q", "-F", "499", "-o", D, "--", sys.executable, f"{R}/scripts/run_miplib_benchmark.py", "--worker-ours", f"{R}/.miplib_cache/{p}.mps", "--time-limit", TL, "--threads", T], env=env, capture_output=True, cwd="/")
SYM = {}
for l in subprocess.run(["nm", SO], capture_output=True, text=True).stdout.splitlines():
    t = l.split()
    if len(t) == 3: SYM[t[2]] = int(t[0], 16)
C = collections.Counter(); tot = 0; fn = FN.split(",")
for l in subprocess.run([PERF, "script", "-F", "comm,ip,sym,symoff", "-i", D], capture_output=True, text=True).stdout.splitlines():
    m = re.match(r"\s*(.*?)\s+([0-9a-f]+)\s+(\S+)\+0x([0-9a-f]+)", l)
    if not m or m[1] != TH: continue
    tot += 1
    if any(f in m[3] for f in fn) and m[3] in SYM: C[(m[3], SYM[m[3]] + int(m[4], 16))] += 1
A = sorted({a for _, a in C}); o = subprocess.run(["addr2line", "-a", "-i", "-e", SO] + [hex(a) for a in A], capture_output=True, text=True).stdout
W, cur = {}, None
for l in o.splitlines():
    if l.startswith("0x"): cur = int(l, 16); W[cur] = []
    else: W[cur].append(l.split(" ")[0])
H = collections.defaultdict(collections.Counter); src = {}
def text(f, n):
    if f not in src: src[f] = open(f"{R}/{f}").read().split("\n") if os.path.exists(f"{R}/{f}") else []
    return src[f][n - 1].strip()[:110] if 0 < n <= len(src[f]) else ""
for (s, a), n in C.items():
    w = next((x for x in W.get(a, []) if "src/mip/" in x or "src/simplex/" in x), "?:0"); f, _, k = w.rpartition(":"); f = f[f.find("src/"):] if "src/" in f else f
    H[s][(f, int(k) if k.isdigit() else 0)] += n
for s, h in sorted(H.items(), key=lambda t: -sum(t[1].values())):
    print(f"\n## {p} {TH} {s[-60:]} {100*sum(h.values())/tot:.1f}% (標本 {tot})")
    for (f, k), n in h.most_common(N): print(f"{100*n/tot:5.1f} {f}:{k} {text(f, k)}")
