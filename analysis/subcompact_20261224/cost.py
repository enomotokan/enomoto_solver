"""詰める手間の合計とサブ MIP の秒の合計 (1T・種 1、秒は並列なので目安): python3 cost.py 出力.json python/ の置き場 並列数 秒 問題の一覧.json...
`ENOMOTO_MIP_SUBCOMPACT_LOG=1` の行 (照合の時間は詰める手間に入らない) を足す。"""
import json, os, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from ceil_ana import X
R = Path(__file__).resolve().parents[2]; O, PY, K, TL = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4]
C = re.compile(r"SUBCOMPACT: columns (\d+) -> (\d+), .* ([\d.]+) ms")
def one(p):
    env = dict({k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}, OPENBLAS_NUM_THREADS="1", PYTHONPATH=PY, ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_THREADS="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_SUBCOMPACT="1", ENOMOTO_MIP_SUBCOMPACT_LOG="1")
    q = subprocess.run([sys.executable, str(R / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(R / f".miplib_cache/{p}.mps"), "--time-limit", TL, "--threads", "1"], env=env, capture_output=True, text=True, errors="replace", cwd="/")
    c = [(int(a), int(b), float(t)) for a, b, t in C.findall(q.stderr)]; s = [float(m[6]) for l in q.stderr.splitlines() if (m := X.match(l))]
    return dict(p=p, calls=len(c), ms=sum(x[2] for x in c), maxms=max([x[2] for x in c], default=0), keep=sum(x[1] / x[0] for x in c) / max(1, len(c)), subs=len(s), sub_s=sum(s), bad=q.stderr.count("SUBCOMPACT_CHECK: BAD"))
with ThreadPoolExecutor(K) as ex: r = list(ex.map(one, sorted({p for f in sys.argv[5:] for p in json.load(open(f))})))
json.dump(r, open(O, "w"), indent=0)
print("| 問題 | 詰めた回数 | 残る列の割合 | 詰める手間の合計 (ms) | 1 回の最大 (ms) | サブ MIP の秒の合計 | 手間/秒 |\n|---|---|---|---|---|---|---|")
for x in sorted(r, key=lambda x: -x["ms"] / max(x["sub_s"], .01)):
    if x["calls"]: print(f"| {x['p']} | {x['calls']} | {x['keep']:.2f} | {x['ms']:.2f} | {x['maxms']:.3f} | {x['sub_s']:.2f} | {x['ms'] / 1e3 / max(x['sub_s'], .01):.3%} |")
print(f"\n合計: 詰める手間 {sum(x['ms'] for x in r) / 1e3:.3f} 秒、サブ MIP {sum(x['sub_s'] for x in r):.1f} 秒、照合の BAD {sum(x['bad'] for x in r)}")
