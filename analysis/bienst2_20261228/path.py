"""P58 で、同点の間の続き (CUTSEL_TIEGO=t) が起きる問題と、起きない問題の道筋の一致を見る: python3 path.py run スレッド 上限秒 並列 / sum
秒は見ないので並列。種 1・元の並び・既定の設定。結果 path.jsonl。sha は、秒の書かれていない根のカットの行 (周・本数・目的値) と終わりのノード数・下界のまとめ。"""
import hashlib, json, os, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; ROOT = D.parents[1]; W = Path("/home/user/es_cut"); OUT = D / "path.jsonl"
R = [json.loads(l) for l in open(OUT)] if OUT.exists() else []
if sys.argv[1] == "sum":
    for th in sorted({r["th"] for r in R}):
        T = {(r["p"], r["arm"]): r for r in R if r["th"] == th}; P = sorted({p for p, _ in T if (p, "r0") in T and (p, "tg2") in T}); fire = [p for p in P if T[p, "tg2"]["fire"]]; rest = [p for p in P if p not in fire]
        print(f"{th}T: {len(P)} 問、続きが起きた {len(fire)}: {fire}"); ok = lambda r: r["status"] in ("optimal", "infeasible")  # noqa: E731
        s = [p for p in rest if ok(T[p, "r0"]) and ok(T[p, "tg2"])]; print(f"  起きない {len(rest)}: 両方解けた {len(s)}、うちノード数・根のカットの周とも一致 {sum(T[p, 'r0']['nodes'] == T[p, 'tg2']['nodes'] and T[p, 'r0']['cuts'] == T[p, 'tg2']['cuts'] for p in s)}")
        u = [p for p in rest if p not in s]; print(f"  解けない {len(u)}: 根のカットの周の列 (短い方の長さまで) が一致 {sum(all(a == b for a, b in zip(T[p, 'r0']['cuts'], T[p, 'tg2']['cuts'])) for p in u)}")
        print("  違い:", [(p, T[p, "r0"]["nodes"], T[p, "tg2"]["nodes"]) for p in s if T[p, "r0"]["nodes"] != T[p, "tg2"]["nodes"]] + [p for p in rest if any(a != b for a, b in zip(T[p, "r0"]["cuts"], T[p, "tg2"]["cuts"]))])
    sys.exit()
sys.path.insert(0, str(ROOT / "scripts")); import run_miplib_benchmark as rb  # noqa: E402
th, tl, par = int(sys.argv[2]), sys.argv[3], int(sys.argv[4]); P = [x if isinstance(x, str) else x[0] for x in json.load(open(ROOT / "analysis/ticksec_20261225/p58.json"))]; done = {(r["p"], r["th"], r["arm"]) for r in R}
def one(a):
    p, arm = a
    if (p, th, arm) in done: return
    s = rb.fetch(p, ROOT / ".miplib_cache"); e = {a: b for a, b in os.environ.items() if not a.startswith("ENOMOTO_")}
    e.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=str(W / "python"), ENOMOTO_MIP_THREADS=str(th), ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_CUTSEL_PROBE_TIE_LOG="1")
    if arm == "tg2": e["ENOMOTO_MIP_CUTSEL_TIEGO"] = "t"
    r = subprocess.run([sys.executable, str(W / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(s), "--time-limit", tl, "--threads", str(th)], env=e, cwd="/", capture_output=True, text=True)
    js = [l for l in r.stdout.splitlines() if l.startswith("{")]; x = json.loads(js[-1]) if js else {"status": "crash"}
    c = [f"{a} {b} {o}" for a, b, o in re.findall(r"^MIP: cut round (\d+): (\d+) cuts \(of .*?obj (\S+) \(", r.stderr, re.M)]
    with open(OUT, "a") as f: f.write(json.dumps(dict(p=p, th=th, tl=tl, arm=arm, fire="tiego" in r.stderr, how=re.findall(r"compared at \d+ rounds \((.*?)\)", r.stderr), status=x.get("status"), time=x.get("time"), nodes=x.get("nodes"), root=x.get("root_bound"), bound=x.get("bound"), cuts=c)) + "\n")
    print(p, th, arm, x.get("status"), x.get("nodes"), flush=True)
with ThreadPoolExecutor(par) as x: list(x.map(one, [(p, a) for p in P for a in ("r0", "tg2")]))
print("end")
