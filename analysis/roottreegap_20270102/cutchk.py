"""出したカットが公開の最適解を切らないかを見る: python3 cutchk.py <解の置き場> <腕の環境変数 A=x[;B=y]> <秒> [種=1] → cutchk.jsonl。
打ち切り値は渡さない (渡すとデバッグ解の方が悪い値になり、検査が働かない)。節 1 まで、1T。LP に足すカットの行 (add_cut_rows) ごとに、デバッグ解での破れを MIP_DEBUG_SOL の行で数える。"""
import json, os, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from common import *
Q, ENV, TL = Path(sys.argv[1]), dict(x.split("=") for x in sys.argv[2].split(";") if x), sys.argv[3]; s = sys.argv[4] if len(sys.argv) > 4 else "1"; W = Path("/home/user/es_rtgd"); P = os.environ["RTG_P"].split(",") if "RTG_P" in os.environ else B + C
def one(p):
    v = {x: y for x, y in os.environ.items() if not x.startswith("ENOMOTO_")} | {"OPENBLAS_NUM_THREADS": "1", "PYTHONPATH": str(W / "python"), "ENOMOTO_MIP_LOG": "1", "ENOMOTO_T_MIP_SEED": s, "ENOMOTO_MIP_THREADS": "1", "ENOMOTO_MIP_NODE_LIMIT": "1", "ENOMOTO_MIP_DEBUG_SOL": str(Q / f"{p}.txt")} | ENV
    L = subprocess.run([sys.executable, str(W / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(MAIN / ".miplib_cache" / f"{p}.mps"), "--time-limit", TL, "--threads", "1"], env=v, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace").stdout.splitlines()
    D_ = [l for l in L if "MIP_DEBUG_SOL" in l]; j = next((json.loads(l) for l in reversed(L) if l.startswith("{")), {}); fe = [m[1] for l in D_ if (m := re.search(r"feasible (\w+)", l))]; cut = [l for l in D_ if "violated by the debug solution" in l]; oth = [l for l in D_ if l not in cut and "feasible" not in l]
    added = sum(int(m[1]) for l in L if (m := re.match(r"MIP: cut round \d+: (\d+) cuts", l))); r = dict(problem=p, env=ENV, seed=s, feas=fe, viol=len(cut), other=len(oth), ex=[l[:300] for l in (cut + oth)[:4]], cuts=added, bound=j.get("bound"), status=j.get("status")); open(D / "cutchk.jsonl", "a").write(json.dumps(r, ensure_ascii=False) + "\n"); print(short(p), "解の確かめ", fe[:2], "カット", added, "破れ", len(cut), "ほか", len(oth), r["bound"], [x[:160] for x in r["ex"][:1]], flush=True)
with ThreadPoolExecutor(4) as ex: list(ex.map(one, P))
