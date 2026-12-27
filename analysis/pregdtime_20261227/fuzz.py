"""PREGD=pge の fuzz: python3 fuzz.py <版> <スレッド> <いつもの一式の件数> <専用の件数>。1T は 4 本、4T は 1 本ずつ。
専用 (scripts/mip_fuzz_equivprobe.py、大きさ 6) は、代入が前処理のほかの手で先に済まないよう PRELCG=P などを付け、かけ直しの上限 0 で早く戻る道を必ず通す"""
import glob, os, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
V, T, N, NE = sys.argv[1:5]; R = str(__import__("pathlib").Path(__file__).resolve().parents[2] / "scripts") + "/"
B = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")} | dict(PYTHONPATH=V, OPENBLAS_NUM_THREADS="1", ENOMOTO_MIP_THREADS=T, FUZZ_THREADS=T, ENOMOTO_MIP_REL_GAP="1e-9", ENOMOTO_MIP_PREGD="pge", ENOMOTO_MIP_LOG="1")
X = dict(kv.split("=") for kv in "ENOMOTO_T_MIP_PROBE_REPRESOLVE_MAX=0 ENOMOTO_MIP_PRR_TIGHT=0 ENOMOTO_MIP_PRELCG=P ENOMOTO_MIP_NO_PROBE_EARLY_REPRESOLVE=1 ENOMOTO_MIP_VUBAGG=0 ENOMOTO_MIP_PAIRROW=0 ENOMOTO_MIP_TREE2_FORCEQ=0".split())
F = "mip_fuzz_equivprobe.py"; q = int(NE) // 4
J = [(F, [str(q), str(100000 + i * q), "6"], X) for i in range(4)] + [(F, [N, "0", "6"], {})]
J += [(os.path.basename(f), ["0", N, T] if "tailbits" in f else [N], {}) for f in sorted(glob.glob(R + "mip_fuzz_*.py")) if F not in f]
def run(j):
    f, a, x = j; t = time.time(); n = 0
    p = subprocess.Popen([sys.executable, R + f, *a], env=B | x, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace", cwd="/"); o = []
    for l in p.stdout:
        if "without probing again" in l: n += 1
        if l.startswith(("seed", "ref seed", "bad", "Traceback", "NG", "ng")) or "bad" in l[:60]: o.append(l.rstrip()[:300])
        last = l.rstrip()[:200]
    return f"{f} {' '.join(a)}{' 強' if x else ''} rc={p.wait()} {time.time() - t:.0f}s 働き {n} | " + " / ".join(o[-4:] or [last])
with ThreadPoolExecutor(4 if T == "1" else 1) as ex:
    for l in ex.map(run, J): print(l, flush=True)
