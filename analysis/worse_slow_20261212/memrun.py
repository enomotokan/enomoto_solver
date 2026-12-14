"""ns1760995 のメモリの山 (HEAD5 の依頼): クリーク行の拡張の上限 (CLQEXT_CAP) のあり・なしで 1T を解き、子の最大 RSS (getrusage) と
拡張の各段の RSS (診断 ENOMOTO_MIP_G5CLQ_RSS) を出す。結果は res_mem.jsonl、標準エラーのログは logs/mem_<タグ>.log.gz。
使い方 (リポジトリの根から、測定用にビルドした版の python で): python analysis/worse_slow_20261212/memrun.py <タグ> <秒> [名前=値 ...]"""
import gzip, json, os, resource, subprocess, sys
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
tag, tl = sys.argv[1], sys.argv[2]
env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
env.update(dict(a.split("=", 1) for a in sys.argv[3:]))
env.update({"ENOMOTO_MIP_LOG": "1", "ENOMOTO_MIP_G5CLQ_RSS": "1", "OPENBLAS_NUM_THREADS": "1"})
mps = rb.fetch("ns1760995", WT / ".miplib_cache")
pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", tl, "--threads", "1"],
                    cwd=WT, env=env, capture_output=True, text=True)
peak = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss // 1024
(D / "logs").mkdir(exist_ok=True)
with gzip.open(D / "logs" / f"mem_{tag}.log.gz", "wt") as f:
    f.write(pr.stderr)
stages = [l for l in pr.stderr.splitlines() if l.startswith("G5CLQ_RSS") or "clique extension:" in l or "root LP -" in l or "root LP stopped" in l]
rec = {"tag": tag, "tl": float(tl), "env": {k: v for k, v in env.items() if k.startswith("ENOMOTO_")}, "peak_rss_mb": peak, "stages": stages}
with open(D / "res_mem.jsonl", "a") as f:
    f.write(json.dumps(rec, ensure_ascii=False) + "\n")
print(tag, "peak", peak, "MB")
print("\n".join(stages))
