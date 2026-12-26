"""DIVEINT (直し 1) と SUBA_STOP=e (直し 2) の当たりの数え (HEAD5 12-26 17:39 の B)。python3 scan.py 作業木。1 本ずつ、続きから回る。
240 問 + P58 (analysis/symrst_20261226/scan.py と同じ並び) を、1T・種 1・根まで (ENOMOTO_MIP_NODE_LIMIT=1、時間の上限 90 秒) で、
ENOMOTO_MIP_DIVEINT=1 と診断 ENOMOTO_MIP_SUBAE_DIAG=1 を付けて 1 回だけ回す。
- di: SUBFIX summary の「DIVEINT: integral dive LPs N accepted M」の (N, M)。M > 0 なら直し 1 が結果を変える
- ae: 「SUBAE_DIAG: outcome stop … worse true/false」の (worse true の数, 全体)。worse true が 1 以上なら、SUBA_STOP=e では
  その根のサブ MIP が打ち切りで止まらず、結果が変わる (そこから後は DIVEINT 入りの道筋なので、1 本目より後の数は目安)"""
import gzip, json, os, re, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; MAIN = D.parents[1]; OUT = D / "scan.jsonl"; WT = sys.argv[1]
sys.path.insert(0, WT + "/scripts"); import run_miplib_benchmark as rb  # noqa: E402
P = [re.sub(r"\.mps(\.gz)?$", "", l.strip()) for l in open(MAIN / "analysis/coll2017_20261219/raw/benchmark-v2.test") if l.strip()]
P += sorted({p[0] for p in json.load(open(MAIN / "analysis/acfix_20261226/pairs_p58_t1.json"))["pairs"]} - set(P))
done = {json.loads(l)["problem"] for l in open(OUT)} if OUT.exists() else set()
CACHE = MAIN / ".miplib_cache"; (D / "logs").mkdir(exist_ok=True)
BOOT = open("/proc/sys/kernel/random/boot_id").read().strip(); SRC = open(WT + "/commit").read().strip()
for p in P:
    if p in done: continue
    had = (CACHE / f"{p}.mps").exists()
    try: mps = rb.fetch(p, CACHE)
    except Exception as x: print(p, "取れない", x, flush=True); continue
    e = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    e.update(OPENBLAS_NUM_THREADS="1", ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_THREADS="1", ENOMOTO_MIP_NODE_LIMIT="1",
             ENOMOTO_MIP_DIVEINT="1", ENOMOTO_MIP_SUBAE_DIAG="1", PYTHONPATH=WT + "/python")
    t0 = time.time()
    try: r = subprocess.run([sys.executable, WT + "/scripts/run_miplib_benchmark.py", "--worker-ours", str(mps), "--time-limit", "90", "--threads", "1"], env=e, capture_output=True, text=True, timeout=400, cwd="/"); t = r.stdout + "\n" + r.stderr
    except subprocess.TimeoutExpired as x: t = "TIMEOUT\n" + (x.stdout or b"").decode() + (x.stderr or b"").decode()
    with gzip.open(D / f"logs/{p}.log.gz", "wt") as f: f.write(t)
    if not had: mps.unlink(missing_ok=True)
    di = [[int(a), int(b)] for a, b in re.findall(r"DIVEINT: integral dive LPs (\d+) accepted (\d+)", t)]
    ae = re.findall(r"SUBAE_DIAG: outcome stop .* worse (true|false)", t)
    row = {"problem": p, "wall": round(time.time() - t0, 1), "di": di, "ae": [ae.count("true"), len(ae)], "timeout": t.startswith("TIMEOUT"), "src": SRC, "boot": BOOT}
    with open(OUT, "a") as f: f.write(json.dumps(row) + "\n")
    print(p, row["wall"], di, row["ae"], flush=True)
print("済み", sum(1 for _ in open(OUT)), "/", len(P))
