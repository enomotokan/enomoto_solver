"""1 ノードあたりの確保・ハッシュ・走査の回数の表。python3 count.py <版,版> <問題:ノードの上限,…>
版は /home/user/es_ab/<版>/python (memcount.py を当てて作ったもの)。1T・種 1・ログつき。走査の要素数は手間の数え (TICKS の prop = 伝播、sep = 分離) を使う。
伝播の prop は、省いた走査も「した」と数えるので版で同じになる (README の 2.2 節)。"""
import json, os, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
WT = Path(__file__).resolve().parents[2]; ARMS = sys.argv[1].split(",")
def run(j):
    (p, nl), a = j
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(OPENBLAS_NUM_THREADS="1", PYTHONHASHSEED="0", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_NODE_LIMIT=nl, PYTHONPATH=f"/home/user/es_ab/{a}/python")
    pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(WT / f".miplib_cache/{p}.mps"), "--time-limit", "300", "--threads", "1"], env=env, capture_output=True, text=True, cwd="/")
    r = next(json.loads(l) for l in reversed(pr.stdout.splitlines()) if l.startswith("{"))
    mc = [int(x) for x in re.findall(r"MEMCOUNT \[(.*)\]", pr.stderr)[-1].split(",")]
    tk = [m for m in re.findall(r"MIP: TICKS cpu \S+ total \d+ lp (\d+) prop (\d+) sep (\d+)", pr.stderr)][-1]
    return p, a, r["nodes"], mc, [int(x) for x in tk]
jobs = [(tuple(q.split(":")), a) for q in sys.argv[2].split(",") for a in ARMS]
print("| 問題 | 版 | ノード | 確保の回数 (万) | うち 4KB 以上 (万) | 確保 (MB) | うち 4KB 以上 | 0 埋め (MB) | 再確保 (万) | SipHash (万) | 速いハッシュ (万) | 伝播の要素 (百万) | 分離の要素 (百万) |\n|" + "---|" * 13)
with ThreadPoolExecutor(3) as ex:
    for p, a, n, m, t in ex.map(run, jobs):
        print(f"| {p} | {a} | {n} | {m[0]/1e4:.1f} | {m[1]/1e4:.2f} | {m[2]/1e6:.0f} | {m[3]/1e6:.0f} | {m[4]/1e6:.0f} | {m[5]/1e4:.1f} | {m[7]/1e4:.1f} | {m[8]/1e4:.1f} | {t[1]/1e6:.0f} | {t[2]/1e6:.1f} |", flush=True)
