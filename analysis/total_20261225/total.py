"""既定化・直しをまとめた効果の測り直し (HEAD5、2026-12-25): P58 を新旧 2 つの版で解く。
python3 total.py スレッド数 [種] → res_total.jsonl (続きから回る)。`python3 total.py sum` で表。
`TOTAL_P=mas74,rout` で問題を絞る (種 1 で遅くなった問題の確かめ用。選んだ問題なので全体の比には混ぜない)。
`TOTAL_A=nc0` で腕を選ぶ (nc0 = 新の版で決め打ちの値をなくす束 10 個を前の形に、tip = 12-26 の先端)。`TOTAL_A="tip;tip:K=V+K2=V2"` (; 区切り) で作業木に環境変数を足した腕。`TOTAL_TL=600` で時間の上限を変える (res_total600.jsonl)。
版は別の作業木 (NEW・OLD)。300 秒・直列、版の順は問題ごとに入れ替え。秒の比は (秒+10) の相乗平均、問題で引き直す bootstrap 95%。
両方時間切れの組は 1。ログは logs/ (.gitignore)。計測中の印 <git dir>/measuring を置く。"""
import atexit, collections, gzip, json, math, os, random, signal, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; W = D.parents[1]; TL = int(os.environ.get("TOTAL_TL", 300)); OUT = D / ("res_total.jsonl" if TL == 300 else f"res_total{TL}.jsonl"); L = D / "logs"
TREE = {"new": Path("/home/user/es_new"), "old": Path("/home/user/es_a705"), "nc0": Path("/home/user/es_new"), "tip": Path("/home/user/es_tip")}; EXTRA = {"nc0": {"ENOMOTO_MIP_NOCONST": "0"}}
P = sorted({j[0] for j in json.load(open(W / "analysis/dynparam_20261223/jobs_b5_p58.json"))}); OK = ("optimal", "infeasible")
R = [json.loads(l) for l in open(OUT)] if OUT.exists() else []
if os.environ.get("TOTAL_P"): P = os.environ["TOTAL_P"].split(",")
def T(x): return min(x.get("time") or TL, TL) if x["status"] in OK else TL
def run(th, s):
    sys.path.insert(0, str(W / "scripts")); import run_miplib_benchmark as rb
    g = lambda t, *a: subprocess.run(["git", "-C", str(t), *a], capture_output=True, text=True, check=True).stdout.strip()
    src = {a: g(t, "rev-parse", "--short=10", "HEAD") for a, t in TREE.items()}
    M = Path(g(W, "rev-parse", "--absolute-git-dir")) / "measuring"; M.write_text(f"pid {os.getpid()}\nwhat total {th}T\nstart {time.strftime('%F %T')}\n")
    atexit.register(lambda: M.exists() and M.read_text().startswith(f"pid {os.getpid()}\n") and M.unlink()); signal.signal(signal.SIGTERM, lambda *a: sys.exit(143))
    L.mkdir(exist_ok=True); done = {(r["p"], r["s"], r["th"], r["a"]) for r in R}
    for i, p in enumerate(P):
        for a in os.environ["TOTAL_A"].split(";" if ";" in os.environ["TOTAL_A"] or ":" in os.environ["TOTAL_A"] else ",") if os.environ.get("TOTAL_A") else ("new", "old") if i % 2 else ("old", "new"):
            if (p, s, th, a) in done: continue
            b, _, kv = a.partition(":")
            env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")} | {"OPENBLAS_NUM_THREADS": "1", "PYTHONPATH": str(TREE[b] / "python"),
                "ENOMOTO_MIP_LOG": "1", "ENOMOTO_MIP_THREADS": str(th), "ENOMOTO_T_MIP_SEED": str(s)} | EXTRA.get(b, {}) | dict(x.split("=", 1) for x in kv.split("+") if x)
            c = [sys.executable, str(TREE[b] / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(rb.fetch(p, W / ".miplib_cache")), "--time-limit", str(TL), "--threads", str(th)]
            try: q = subprocess.run(c, env=env, capture_output=True, text=True, errors="replace", timeout=TL * 1.5 + 120, cwd="/"); o, e, rc = q.stdout, q.stderr, q.returncode
            except subprocess.TimeoutExpired: o, e, rc = "", "", "timeout"
            ls = o.strip().splitlines(); x = json.loads(ls[-1]) if ls and ls[-1].startswith("{") else {"status": "crash", "rc": rc}
            with gzip.open(L / f"{p}_{a}_s{s}_t{th}{'' if TL == 300 else f'_{TL}'}.log.gz", "wt") as f: f.write(o + "\n" + e)
            with open(OUT, "a") as f: f.write(json.dumps({"p": p, "s": s, "th": th, "a": a, "src": src[b], "at": time.strftime("%m-%d %H:%M"), "result": x}) + "\n")
            print(p, s, f"{th}T", a, x["status"], x.get("time"), x.get("nodes"), x.get("objective"), x.get("bound"), flush=True)
    print(f"total {th}T 種 {s} 全部終わり")
def summ():
    X = collections.defaultdict(dict)
    for r in R: X[r["th"], r["s"]][r["p"], r["a"]] = r["result"]
    for (th, s), v in sorted(X.items()):
        ps = [p for p in P if (p, "new") in v and (p, "old") in v]
        if not ps: continue
        q = {p: math.log((T(v[p, "new"]) + 10) / (T(v[p, "old"]) + 10)) for p in ps}; g = lambda l: math.exp(sum(l) / len(l))
        random.seed(1); b = sorted(g(random.choices(list(q.values()), k=len(ps))) for _ in range(10000)); n = {a: sum(v[p, a]["status"] in OK for p in ps) for a in ("new", "old")}
        print(f"\n{th}T 種 {s}: {len(ps)} 問、新÷旧 {g(list(q.values())):.3f} [{b[250]:.3f}, {b[9749]:.3f}]、解けた数 旧 {n['old']} → 新 {n['new']}")
        print("| 問題 | 旧の秒 | 新の秒 | 比 | 旧 (状態・解・下界) | 新 (状態・解・下界) |\n|---|---|---|---|---|---|")
        f = lambda x: " ".join([x["status"]] + [f"{x[k]:.7g}" if x.get(k) is not None else "—" for k in ("objective", "bound")])
        for p in sorted(ps, key=q.get):
            if abs(q[p]) > math.log(1.2): print(f"| {p} | {T(v[p, 'old']):.1f} | {T(v[p, 'new']):.1f} | {math.exp(q[p]):.2f} | {f(v[p, 'old'])} | {f(v[p, 'new'])} |")
        for p in ps:
            o, w = v[p, "old"], v[p, "new"]
            if "crash" in (o["status"], w["status"]): print("crash", p, o["status"], w["status"])
            if o["status"] == w["status"] == "optimal" and abs(o["objective"] - w["objective"]) > 1e-4 * max(1, abs(o["objective"])): print("目的値の食い違い", p, o["objective"], w["objective"])
            if o["status"] in OK and w["status"] in OK and o["status"] != w["status"]: print("状態の食い違い", p, o["status"], w["status"])
if __name__ == "__main__":
    if sys.argv[1] == "sum": summ()
    else: run(int(sys.argv[1]), int(sys.argv[2]) if len(sys.argv) > 2 else 1)
