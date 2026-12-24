"""束 A の確かめの続き: P58 の外の難しい問題・サブ MIP を多く使う問題で、前後の道筋が同じか (1T、SBQUOT、2026-12-24)。
python3 hard.py <前の作業木> <後の作業木> <問題を置く所> [上限の秒 (既定 300)] [スレッド数 (既定 1)] [問題...]
問題ごとに前後を続けて解く (1T は 4 問ずつ並べる)。両方が最適まで解けたら状態・ノード数・目的値・下界と tick の行、時間切れなら tick の行の
共通の長さ (終わりの 3 行は止めた時刻で変わるので除く) を比べる。4T は道筋が走りごとに変わるので、状態・目的値・秒だけを出す。"""
import json, os, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
A, B, DIR = sys.argv[1], sys.argv[2], Path(sys.argv[3]); TL = sys.argv[4] if len(sys.argv) > 4 else "300"; TH = sys.argv[5] if len(sys.argv) > 5 else "1"
import re
SEC = re.compile(r"(?:expected |time left )Some\([^)]*\)|secs \d+(?:\.\d+)?|\d+(?:\.\d+)?(?:e-?\d+)? ?(?:ms|us|µs|s|秒)\b")
P = sys.argv[6:] or "ex10 ex9 dano3_5 germanrr cmflsp50-24-8-8 neos-957323 irp csched007 bnatt400 net12 fastxgemm-n2r6s0t2 swath3 physiciansched3-3 supportcase33 cod105 rococoC10-001000 mzzv11 lotsize chromaticindex512-7 sct2".split()
sys.path.insert(0, A + "/scripts")
import run_miplib_benchmark as rb  # noqa: E402
def one(wt, mps):
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=wt + "/python", ENOMOTO_MIP_THREADS=TH, ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_LOG="1")
    r = subprocess.run([sys.executable, wt + "/scripts/run_miplib_benchmark.py", "--worker-ours", str(mps), "--time-limit", TL, "--threads", TH], env=env, cwd="/", capture_output=True, text=True)
    js = [l for l in r.stdout.splitlines() if l.startswith("{")]
    return (json.loads(js[-1]) if js else {"status": f"crash {r.returncode}"}), [SEC.sub("#", l) for l in r.stderr.splitlines() if "tick" in l], r.stderr
def go(p):
    mps = rb.fetch(p, DIR); r = [one(w, mps) for w in (A, B)]
    for t, x in zip("ab", r): (DIR / f"{p}_{TH}_{t}.log").write_text(x[2])
    return p, r
bad = 0
with ThreadPoolExecutor(4 if TH == "1" else 1) as ex:
    for p, ((x, t, _), (y, u, _)) in ex.map(go, P):
        s = f"{x.get('status')}/{y.get('status')} ノード {x.get('nodes')}/{y.get('nodes')} 目的値 {x.get('objective')}/{y.get('objective')} 秒 {x.get('time', 0):.1f}/{y.get('time', 0):.1f}"
        if TH != "1": print(p, s, flush=True); continue
        done = x.get("status") == y.get("status") == "optimal"
        if done: ok = t == u and all(x.get(k) == y.get(k) for k in ("nodes", "objective", "bound")); n = len(t)
        else: n = max(min(len(t), len(u)) - 3, 0); ok = t[:n] == u[:n]
        bad += not ok
        w = "" if ok else next((f"\n  {i} - {a[:260]}\n  {i} + {b[:260]}" for i, (a, b) in enumerate(zip(t, u)) if a != b), " 行数だけ違う")
        print("同じ" if ok else "違う", p, s, f"比べた tick の行 {n}", w, flush=True)
print(f"{len(P)} 問中 違う {bad}")
