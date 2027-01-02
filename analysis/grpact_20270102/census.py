"""3 の数え: 当方の前処理の後 (GRPACT なし) の問題で、列ごとの締めを止まるまで回した後に、組で新しく締まる分を数える。
python3 census.py <出力.jsonl> <並列> [問題,..] → 1 問 1 行。計測中の台では回さない (秒は見ない数えなので並列でよい)。"""
import json, os, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
H = Path(__file__).resolve().parent; W = H.parents[1]; out = Path(sys.argv[1]); s = json.load(open(W / "analysis/formgen_20270102/sets.json"))
P = sys.argv[3].split(",") if len(sys.argv) > 3 else sorted(s["used"] + s["hold"], key=lambda p: (W / f".miplib_cache/{p}.mps").stat().st_size)
done = {json.loads(l)["p"] for l in open(out)} if out.exists() else set()
env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")} | dict(OPENBLAS_NUM_THREADS="1", ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_DIAG_GRPACT="stop", ENOMOTO_T_MIP_SEED="1", PYTHONPATH=os.environ.get("GRPV", "/home/user/grp/v") + "/python")
def one(p):
    try: e = subprocess.run([sys.executable, str(W / "analysis/rel240g_20261228/worker.py"), "ours", str(W / f".miplib_cache/{p}.mps"), "300", "1", "1e-4"], env=env, capture_output=True, text=True, errors="replace", cwd="/", timeout=400)
    except subprocess.TimeoutExpired: r = dict(p=p, err="timeout")
    else:
        m = re.search(r"GRPACT-CENSUS (\{.*\})", e.stderr); r = dict(p=p) | (json.loads(m[1].replace("true", "true")) if m else dict(err=(e.stdout.strip().splitlines() or [e.stderr[-200:]])[-1][:200]))
    open(out, "a").write(json.dumps(r) + "\n"); return r
with ThreadPoolExecutor(int(sys.argv[2])) as ex:
    for r in ex.map(one, [p for p in P if p not in done]): print(r["p"], r.get("err") or {k: {a: b for a, b in r[k].items() if b and a not in ("srcs", "exact", "work", "s", "rows")} for k in "brc"}, flush=True)
