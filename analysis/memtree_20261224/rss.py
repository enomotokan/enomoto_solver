"""最大 RSS と、開いたノードの持ち物の大きさ。python3 rss.py <版> <秒> <スレッド,…> <問題,…>
ENOMOTO_MIP_MEM2=pb (既定の p に、合計の目安の数えを足す) を大きい上限で使い、捨てる処理は起こさずに合計の最大だけを読む。"""
import json, os, re, subprocess, sys
from pathlib import Path
WT = Path(__file__).resolve().parents[2]; A, TL = sys.argv[1:3]
print("| 問題 | T | 状態 | ノード | 開いたノード (終わり) | 最大 RSS (MB) | 待ち行列の持ち物の最大 (MB) |\n|" + "---|" * 7)
for p in sys.argv[4].split(","):
    for t in sys.argv[3].split(","):
        env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
        env.update(OPENBLAS_NUM_THREADS="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_MEM2="pb", ENOMOTO_T_MIP_MEM2_BUDGET_MB="100000", PYTHONPATH=f"/home/user/es_ab/{A}/python")
        pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(WT / f".miplib_cache/{p}.mps"), "--time-limit", TL, "--threads", t], env=env, capture_output=True, text=True, cwd="/")
        r = next(json.loads(l) for l in reversed(pr.stdout.splitlines()) if l.startswith("{"))
        rss = max([int(x) for x in re.findall(r"peak rss (\d+) MB", pr.stderr)] or [-1]); op = re.findall(r"open +(\d+)", pr.stderr)
        m2 = [l for l in pr.stderr.splitlines() if "MEM2" in l]
        q = max([float(x) for l in m2 for x in re.findall(r"peak ([\d.]+) MB", l)] or [-1])
        print(f"| {p} | {t} | {r['status']} | {r['nodes']} | {op[-1] if op else '-'} | {rss} | {q} |", flush=True)
