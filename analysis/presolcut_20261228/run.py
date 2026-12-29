"""全部の組を回す (環境変数 SCRIPT で check.py の代わりの台本、ARGS でその後の引数、ONLY=0d,1d で組、PROBS=ファイル で問題を絞る): python run.py <版> <作業場所> <結果.jsonl> [並列 4]。済みは飛ばす。並べ替えの種 0 (元)〜4 × ENOMOTO_MIP_REORDER の 0・既定 (d)。小さい問題から"""
import json, os, resource, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; M = D.parents[1]
ver, W, out = sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3])
P = [f.stem for f in (W / "sol").glob("*.json") if json.load(open(f))["ok"]]
if os.environ.get("PROBS"): P = [p for p in P if p in open(os.environ["PROBS"]).read().split()]
P.sort(key=lambda p: ((M / f".miplib_cache/{p}.mps").stat().st_size, p))
done = {(r["p"], r["seed"], r["reo"]) for r in map(json.loads, out.open())} if out.exists() else set()
_b = int(os.environ.get("MEMGB", "8")) << 30  # 仮想メモリの上限。4T では 8 だとスレッドを作れないことがある (swath1・swath3)
lim = lambda: resource.setrlimit(resource.RLIMIT_AS, (_b, _b))


def one(k):
    p, s, o = k
    try: c = subprocess.run([sys.executable, str(D / os.environ.get("SCRIPT", "check.py")), ver, str(W), p, str(s), o, *os.environ.get("ARGS", "").split()], capture_output=True, text=True, timeout=1200, preexec_fn=lim); l = c.stdout.strip().splitlines(); err = c.stderr[-300:]
    except subprocess.TimeoutExpired: l, err = [], "timeout"
    r = json.loads(l[-1]) if l and l[-1].startswith("{") else dict(p=p, seed=s, reo=o, res="fail", err=err)
    with out.open("a") as h: h.write(json.dumps(r, ensure_ascii=False) + "\n")


J = [(p, s, o) for s, o in ((0, "0"), (1, "0"), (2, "0"), (1, "d"), (3, "0"), (4, "0"), (2, "d"), (3, "d"), (4, "d"), (0, "d")) for p in P if not os.environ.get("ONLY") or f"{s}{o}" in os.environ["ONLY"].split(",")]
with ThreadPoolExecutor(int(sys.argv[4]) if len(sys.argv) > 4 else 4) as ex: list(ex.map(one, [k for k in J if k not in done]))
print("終わり", len(J))
