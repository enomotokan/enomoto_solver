"""束 A (決め打ちの値を消す) の前後で道筋が同じかの確かめ (HEAD5 の依頼、2026-12-24、SBQUOT)。
python3 cmp.py run <作業木> <出力の名前> [スレッド数 (既定 1)]  … 下の問題を解いて out/<名前>/ にログと結果を残す (4 本ずつ並べる。1T だけ。時間は比べない)
python3 cmp.py diff <前の名前> <後の名前>          … 状態・ノード数・目的値・下界と、ログの tick の行 (秒を除く) を比べる
問題は P58 のうち tonight4 の 1T 種 1 (n4_post) で最適まで解けた 48 問。上限 900 秒 (並べて遅くなっても時間切れで道筋が変わらないように)。"""
import json, os, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; MAIN = D.parents[1]
T = {}
for f in ("res_t1_A_GU3W", "res_t1_B_FKBv"):
    for l in open(D.parent / f"tonight4_20261223/{f}.jsonl"):
        r = json.loads(l)
        if r["seed"] == 1 and r["tag"] == "n4_post" and r["result"]["status"] == "optimal": T[r["problem"]] = r["result"]["time"]
P = sorted(T, key=lambda p: -T[p])
SEC = re.compile(r"(?:expected |time left )Some\([^)]*\)|secs \d+(?:\.\d+)?|\d+(?:\.\d+)?(?:e-?\d+)? ?(?:ms|us|µs|s|秒)\b")
def ticks(txt):
    return [SEC.sub("#", l) for l in txt.splitlines() if "tick" in l]
if sys.argv[1] == "run":
    wt = Path(sys.argv[2]); out = D / "out" / sys.argv[3]; out.mkdir(parents=True, exist_ok=True)
    sys.path.insert(0, str(wt / "scripts"))
    import run_miplib_benchmark as rb  # noqa: E402
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=str(wt / "python"), ENOMOTO_MIP_THREADS="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_LOG="1")
    def go(p):
        mps = rb.fetch(p, MAIN / ".miplib_cache")
        r = subprocess.run([sys.executable, str(wt / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", "900", "--threads", "1"], env=env, cwd="/", capture_output=True, text=True)
        js = [l for l in r.stdout.splitlines() if l.startswith("{")]
        res = json.loads(js[-1]) if js else {"status": "crash", "rc": r.returncode}
        (out / f"{p}.log").write_text(r.stderr); (out / f"{p}.json").write_text(json.dumps(res))
        print(p, res.get("status"), res.get("nodes"), res.get("time"), flush=True)
    with ThreadPoolExecutor(4) as ex: list(ex.map(go, P))
else:
    a, b = (D / "out" / x for x in sys.argv[2:4]); bad = 0; nl = 0
    for p in P:
        x, y = (json.loads((d / f"{p}.json").read_text()) for d in (a, b))
        why = [k for k in ("status", "nodes", "objective", "bound", "root_bound") if x.get(k) != y.get(k)]
        t, u = (ticks((d / f"{p}.log").read_text()) for d in (a, b)); nl += len(t)
        if t != u: why.append("tick の行: " + next((f"{i}\n   - {v[:300]}\n   + {w[:300]}" for i, (v, w) in enumerate(zip(t, u)) if v != w), f"行数 {len(t)}/{len(u)}"))
        if why: bad += 1; print("違う", p, x.get("nodes"), y.get("nodes"), *why)
    print(f"{len(P)} 問中 違う {bad}、比べた tick の行 {nl}")
