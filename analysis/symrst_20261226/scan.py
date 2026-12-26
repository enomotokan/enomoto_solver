"""再スタートで対称性が失われる問題の広さ (HEAD5 12-26) の 1 段目: 240 問 + P58 の残りを前処理だけ (ENOMOTO_MIP_DEBUG_PRETIME=stop、1T・種 1) で回し、
前処理の後の軌道固定の生成元・オービトープ・lex の行・packing orbisack の数を数える。python3 scan.py 作業木。1 本ずつ、続きから回る。
sym0 = "orbital fixing with G of" の G、gens = 最後の要約の生成元、orbitopes = ORBGRP の数、pplex = packing orbisack の数、lex = lex-leader の行。"""
import gzip, json, os, re, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; MAIN = D.parents[1]; OUT = D / "scan.jsonl"; WT = sys.argv[1]
sys.path.insert(0, WT + "/scripts"); import run_miplib_benchmark as rb  # noqa: E402
P = [re.sub(r"\.mps(\.gz)?$", "", l.strip()) for l in open(MAIN / "analysis/coll2017_20261219/raw/benchmark-v2.test") if l.strip()]
P += sorted({p[0] for p in json.load(open(MAIN / "analysis/acfix_20261226/pairs_p58_t1.json"))["pairs"]} - set(P))
done = {json.loads(l)["problem"] for l in open(OUT)} if OUT.exists() else set()
CACHE = MAIN / ".miplib_cache"; (D / "logs_scan").mkdir(exist_ok=True)
BOOT = open("/proc/sys/kernel/random/boot_id").read().strip()
for p in P:
    if p in done: continue
    had = (CACHE / f"{p}.mps").exists()
    try: mps = rb.fetch(p, CACHE)
    except Exception as x: print(p, "取れない", x, flush=True); continue
    e = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    e.update(OPENBLAS_NUM_THREADS="1", ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_THREADS="1", ENOMOTO_MIP_DEBUG_PRETIME="stop", ENOMOTO_MIP_SYMBRK_DIAG="1", PYTHONPATH=WT + "/python")
    t0 = time.time()
    try: r = subprocess.run([sys.executable, WT + "/scripts/run_miplib_benchmark.py", "--worker-ours", str(mps), "--time-limit", "600", "--threads", "1"], env=e, capture_output=True, text=True, timeout=900, cwd="/"); t = r.stdout + "\n" + r.stderr
    except subprocess.TimeoutExpired as x: t = "TIMEOUT\n" + (x.stdout or b"").decode() + (x.stderr or b"").decode()
    with gzip.open(D / f"logs_scan/{p}.log.gz", "wt") as f: f.write(t)
    if not had: mps.unlink(missing_ok=True)
    g = lambda pat: [int(a) for a in re.findall(pat, t)]
    summ = re.findall(r"MIP: symmetry: (\d+) generators, (\d+) orbits on (\d+) columns, (\d+) lex-leader rows", t)
    row = {"problem": p, "wall": round(time.time() - t0, 1), "sym0": g(r"orbital fixing with (\d+) of"), "orbitopes": g(r"ORBGRP: (\d+) orbitopes"), "pplex": g(r"(\d+) packing orbisacks"),
           "summary": [[int(b) for b in a] for a in summ], "pretime": [float(a) for a in re.findall(r"PRETIME total=([\d.]+)", t)], "timeout": t.startswith("TIMEOUT"), "boot": BOOT}
    with open(OUT, "a") as f: f.write(json.dumps(row) + "\n")
    print(p, row["wall"], row["sym0"], row["orbitopes"], row["pplex"], row["summary"], flush=True)
print("済み", sum(1 for _ in open(OUT)), "/", len(P))
