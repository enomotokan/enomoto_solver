"""ORBPP_REPROBE の手間の直しの前後 (base・fix) を流し、対称性の段の行 (ORBPP_REPROBE・ORBPP cond・ORBDIR) と道筋 (節点・反復・目的) を比べる。
python3 repchk.py run <出力.jsonl> <秒> <スレッド数> <並列数> <名前の一覧> [NAME=値 ...] / python3 repchk.py cmp <出力.jsonl>
比べるのは行の数字 (最後の秒は除く)。版は /home/user/es_fix_so/{base,fix} の enomoto_solver。"""
import json, os, re, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
C = "/home/user/enomoto_solver/.miplib_cache"; W = "/home/user/es_fix/scripts/run_miplib_benchmark.py"
def one(p, v, tl, th, extra):
    e = {k: x for k, x in os.environ.items() if not k.startswith("ENOMOTO_")}
    e.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=f"/home/user/es_fix_so/{v}", ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_THREADS=str(th), **extra)
    r = subprocess.run([sys.executable, W, "--worker-ours", f"{C}/{p}.mps", "--time-limit", str(tl), "--threads", str(th)], env=e, capture_output=True, text=True, errors="replace")
    js = [l for l in r.stdout.splitlines() if l.startswith("{")]; x = json.loads(js[-1]) if js else {"status": f"crash {r.returncode}"}
    st = [l for l in r.stderr.splitlines() if re.search(r"ORBPP_REPROBE:|ORBPP cond:|ORBDIR:", l)]
    return {"p": p, "v": v, "tl": tl, "th": th, "st": st, "it": re.findall(r"RANGECHK: dual simplex iterations.*", r.stderr), **{k: x.get(k) for k in ("status", "objective", "nodes", "time")}}
if sys.argv[1] == "run":
    out, tl, th, np = sys.argv[2], float(sys.argv[3]), int(sys.argv[4]), int(sys.argv[5]); ps = open(sys.argv[6]).read().split(); ex = dict(a.split("=", 1) for a in sys.argv[7:])
    done = {(r["p"], r["v"]) for r in map(json.loads, open(out))} if os.path.exists(out) else set()
    J = [(p, v) for i, p in enumerate(ps) for v in (("base", "fix") if i % 2 else ("fix", "base")) if (p, v) not in done]
    def go(j):
        r = one(*j, tl, th, ex)
        with open(out, "a") as f: f.write(json.dumps(r) + "\n")
    with ThreadPoolExecutor(np) as x: list(x.map(go, J))
else:
    R = {(r["p"], r["v"]): r for r in map(json.loads, open(sys.argv[2]))}; P = sorted({p for p, _ in R})
    cut = lambda L: [re.sub(r" \([\d.]+s\)\s*$", "", l) for l in L]; sec = lambda L: sum(float(m[1]) for l in L if (m := re.search(r"\(([\d.]+)s\)\s*$", l)))
    act = [p for p in P if R[p, "base"]["st"]]; print("問題", len(P), "この段の行がある", len(act), "落ち", [k for k, r in R.items() if str(r["status"]).startswith("crash")])
    ds = [p for p in act if cut(R[p, "base"]["st"]) != cut(R[p, "fix"]["st"])]; print("段の結果が違う", len(ds), ds)
    opt = lambda p: all(str(R[p, v]["status"]).lower() == "optimal" for v in ("base", "fix"))
    dp = [p for p in P if opt(p) and any(R[p, "base"][k] != R[p, "fix"][k] for k in ("nodes", "it"))]; print("両方で解けた", sum(map(opt, P)), "そのうち道筋が違う", dp)
    print("目的が違う", [p for p in P if opt(p) and abs(R[p, "base"]["objective"] - R[p, "fix"]["objective"]) > 1e-6 * max(1, abs(R[p, "base"]["objective"]))])
    for p in act:
        a, b = R[p, "base"], R[p, "fix"]; print(p, f"段 {sec(a['st']):.2f} → {sec(b['st']):.2f} 秒", f"全体 {a['status']} {a['time']:.1f} → {b['status']} {b['time']:.1f}", "違う" if p in ds else "同じ")
        if p in ds: print("   base", *cut(a["st"]), sep="\n     "); print("   fix", *cut(b["st"]), sep="\n     ")
