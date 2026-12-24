"""罰金の列のうち費用の大きい段を下限に固定した問題 (gap) と元の問題 (org) を当方で解き比べる: python3 tier.py [分=100] [問題...] → res_tier.jsonl (続きから)
対象: scan.jsonl で、根の LP が下限に置く罰金の列 (連続・一般整数) を持つ問題 (dws008-01 を含む)。
段の決め方: その列の費用を並べ、隣との比がいちばん大きい隙間 (同じ大きさが並んだら費用の大きい側) より上を全部固定する。費用が 1 種類なら全部。
1T・種 1・300 秒。2 問 × 2 腕の 4 本を同時に回す (秒は混みで濁るが 2 腕に同じにかかる)。問題ファイルの側だけを変え、解き方は変えない。版は es_gapnow。
fixed = 固定した列の数、cost = その費用の最小。gap の解は元の問題でも同じ目的値の解になる (上限を下げただけ)。
環境変数 FIXLIST=1 なら固定する列を fixlist.json.gz (fixlist.py で作る) から読む (highspy の要らない台用)。WT = 版の作業木。
inc = [起動からの実時間, 目的値, 出どころ] (前処理が消した定数は足していない値のことがある。最後の値は objective を見る)。"""
import atexit, json, os, re, subprocess, sys, threading, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; ARG = sys.argv[1:]; sys.argv[1:] = ARG[:1] or ["100"]
sys.path.insert(0, str(D.parent / "gapnow_20261223/vbcount")); sys.path.insert(0, str(D))
import scan
import vbcount as V
SEED = os.environ.get("SEED", "1"); SX = "" if SEED == "1" else f"_s{SEED}"  # 種 (1 以外は res_tier_s2.jsonl のように分け、ログの名前にも付ける)
BIN = os.environ.get("BIN") == "1"  # 0-1 の列しか持たない 18 問 (0-1 も段に入れる) → res_tier_bin.jsonl
MAKE = f"BIN = {BIN}\n" + scan.CODE.split('print("RES')[0] + r'''
q = at if BIN else at & (~I | (up - lo > 1.5)); u = np.unique(c[q]); t = float(u[0])
if len(u) > 1:
    rt = u[1:] / u[:-1]; t = float(u[1:][np.where(rt >= rt.max() * (1 - 1e-3))[0][-1]]) if rt.max() > 1 + 1e-3 else t
J = np.where(q & (c >= t * (1 - 1e-9)))[0]
g = highspy.Highs(); g.setOptionValue("output_flag", False); g.readModel(sys.argv[1]); g.writeModel(sys.argv[3])
for j in J: g.changeColBounds(int(j), float(lo[j]), float(lo[j]))
g.writeModel(sys.argv[4]); print("RES " + json.dumps(dict(fixed=len(J), cost=float(t), at=int(q.sum()), classes=int(len(np.unique(np.round(c[q], 6)))))))
'''
def by_list(src, p, org, gap):
    """fixlist.json.gz の列 (名前, 値) を固定した問題を、highspy なしで作る: org = 元のファイルの写し、gap = その列の境界の行を消して FX の行を足したもの"""
    import gzip
    r = json.load(gzip.open(D / "fixlist.json.gz", "rt"))[p]; L = (gzip.open if str(src).endswith(".gz") else open)(src, "rt").read().splitlines(); org.write_text("\n".join(L) + "\n")
    b = next((i for i, l in enumerate(L) if l.split()[:1] == ["BOUNDS"]), None); e = next(i for i, l in enumerate(L) if l.startswith("ENDATA")); s = "BND"
    if b is not None: s = L[b + 1].split()[1]
    if b is not None: C = {n for n, _ in r["cols"]}; L[b + 1:e] = [l for l in L[b + 1:e] if not C & set(l.split()[1:3])]; e = next(i for i, l in enumerate(L) if l.startswith("ENDATA"))  # その列の元の境界の行は消す
    gap.write_text("\n".join(L[:e] + ([] if b is not None else ["BOUNDS"]) + [f" FX {s} {n} {v!r}" for n, v in r["cols"]] + L[e:]) + "\n"); return {k: r[k] for k in ("fixed", "cost", "at", "classes")}
if __name__ == "__main__":
    if V.MARK.exists(): sys.exit("ほかの計測中")
    V.MARK.write_text(f"pid {os.getpid()}\nwhat gapnow pen tier\n"); atexit.register(lambda: V.MARK.unlink(missing_ok=True))
    WT = Path(os.environ.get("WT", V.ROOT.parent / "es_gapnow")); W = V.FULL / "tier"; W.mkdir(exist_ok=True); O = D / f"res_tier{'_bin' if BIN else ''}{SX}.jsonl"; TL = int(os.environ.get('TL', '300'))
    env = {k: v for k, v in V.env0.items() if not k.startswith("ENOMOTO_")}; env.update(PYTHONPATH=str(WT / "python"), ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED=SEED)
    done = {json.loads(l)["problem"] for l in open(O)} if O.exists() else set()
    S = [r for r in map(json.loads, open(D / "scan.jsonl")) if r["r"].get("at", 0) > 0 and (r["r"]["at_cont"] + r["r"]["at_genint"] == 0) == BIN]
    # 費用の段の差が大きい問題から
    S.sort(key=lambda r: -max(r["r"]["costs"]) / max(min(r["r"]["costs"]), 1e-9)); T = [r for r in S if r["problem"] not in done and (len(ARG) < 2 or r["problem"] in ARG[1:])]
    def arm(p, a, f):
        t0 = time.time(); inc = []; e = W / f"{p}_{a}{SX}.err"
        q = subprocess.Popen([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(f), "--time-limit", str(TL), "--threads", "1"], env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, errors="replace", cwd="/")
        out = []; th = threading.Thread(target=lambda: out.append(q.stdout.read())); th.start()
        with open(e, "w") as g:
            for l in q.stderr:
                w = time.time() - t0; g.write(f"[{w:8.2f}] {l}"); m = re.match(r"MIP: new incumbent (\S+) at node (\d+) .*\[(.*)\]", l)
                if m: inc.append([round(w, 2), float(m[1]), m[3]])
        q.wait(); th.join(); x = next((json.loads(l) for l in reversed(out[0].splitlines()) if l.startswith("{")), {"status": "crash"})
        return dict(rc=q.returncode, **{k: x.get(k) for k in ("status", "objective", "bound", "nodes", "time", "first_solution_time")}, inc=inc)
    def job(r):
        if time.time() - V.T0 > V.MIN * 60: return
        p = r["problem"]; rec = dict(problem=p, set=r["set"], best=r["best"], gap600=r["gap"]); F = {a: W / f"{p}_{a}{SX}.mps" for a in ("org", "gap")}
        try:
            m, tmp = V.fetch(p)
            if os.environ.get("FIXLIST") == "1": rec.update(by_list(m, p, F["org"], F["gap"]))
            else:
                q = subprocess.run([sys.executable, "-c", MAKE, str(m), str(r["bad"]), str(F["org"]), str(F["gap"])], capture_output=True, text=True, timeout=600, env=dict(os.environ, OPENBLAS_NUM_THREADS="1"), cwd="/")
                rec.update(next((json.loads(l[4:]) for l in q.stdout.splitlines() if l.startswith("RES ")), {"error": q.stderr[-200:]}))
            if tmp: m.unlink(missing_ok=True)
            if "error" not in rec:
                with ThreadPoolExecutor(2) as ex: rec.update(zip(F, ex.map(lambda a: arm(p, a, F[a]), F)))
        except Exception as ex: rec["error"] = repr(ex)[:200]
        for f in F.values(): f.unlink(missing_ok=True)
        with V.LOCK:
            open(O, "a").write(json.dumps(rec) + "\n")
            print(time.strftime("%H:%M:%S"), p, rec.get("error"), rec.get("fixed"), rec.get("cost"), "best", r["best"], {a: [rec[a][k] for k in ("status", "objective", "time")] for a in F if a in rec}, flush=True)
    with ThreadPoolExecutor(2) as ex: list(ex.map(job, T))
    print("rest", len(S) - len({json.loads(l)["problem"] for l in open(O)}))
