"""python3 smaps.py <問題> <版> <スレッド> <秒> <出力> [ENV=..]: 求解の間 1 秒ごとに RSS を見て、最大を更新したとき /proc/PID/smaps を種類ごとに足す (KB → MB)。
heap = glibc の主の領域、arena = glibc のスレッドの領域 (64 MB 区切り)、big = 1 つずつ mmap した大きな配列、mi = mimalloc の領域 (1 GB の予約)"""
import json, os, re, subprocess, sys, time, collections
p, v, T, TL, O = sys.argv[1:6]; P = "/home/user/es_v/" + v
e = {q: w for q, w in os.environ.items() if not q.startswith("ENOMOTO_")}
e.update(PYTHONPATH=P + "/python", OPENBLAS_NUM_THREADS="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_THREADS=T, **dict(a.split("=", 1) for a in sys.argv[6:]))
t0 = time.time(); q = subprocess.Popen([sys.executable, P + "/scripts/run_miplib_benchmark.py", "--worker-ours", f"/home/user/enomoto_solver/.miplib_cache/{p}.mps", "--time-limit", TL, "--threads", T], env=e, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, cwd="/")
best = 0; f = open(O, "w")
while q.poll() is None:
    time.sleep(1)
    try: r = int(re.search(r"VmRSS:\s+(\d+)", open(f"/proc/{q.pid}/status").read())[1]) / 1024
    except Exception: break
    if r < best * 1.01: continue
    best = r; g = collections.Counter(); sz = collections.Counter(); top = []
    try: L = open(f"/proc/{q.pid}/smaps").read().splitlines()
    except Exception: break
    for l in L:
        m = re.match(r"([0-9a-f]+)-([0-9a-f]+) (\S+) \S+ \S+ (\S+)\s*(.*)", l)
        if m: a, b = int(m[1], 16), int(m[2], 16); nm = m[5]; continue
        if l.startswith("Rss:"):
            x = int(l.split()[1]) / 1024; s = (b - a) / 2**20
            k = "heap" if nm == "[heap]" else "file" if nm and not nm.startswith("[anon") else "mi" if s >= 900 or (s % 32 == 0 and s >= 64 and a % 2**25 == 0 and s != 64) else "arena" if a % 2**26 == 0 and s <= 64 else "big"
            g[k] += x; sz[k] += s; top.append((round(x), round(s), hex(a), nm))
    f.write(json.dumps(dict(t=round(time.time() - t0), rss=round(r), rss_by={k: round(x) for k, x in g.items()}, size_by={k: round(x) for k, x in sz.items()}, top=sorted(top, reverse=True)[:25])) + "\n"); f.flush()
print("最大", round(best)); print(open(O).read().splitlines()[-1])
