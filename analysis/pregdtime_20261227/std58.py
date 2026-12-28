"""P58 の標準の組 (×1・q1・q2 の 174 本、1T・種 1・60 秒、1 本ずつ) を既定と pge で交互に解く: python3 std58.py <版 (fire58.py と同じ計測用)>。済みは飛ばす (結果 std58.jsonl)。
集計だけ: python3 std58.py tab。環境変数で組を変える: OUT (結果のファイル)・TH (スレッド)・TL (秒)・QS (並び、×1 は空)・SEEDS・PS (問題)・FIRED=1 (先に pge で解き、働いた組だけ続けて既定を解く。働かない組は 1 と置く)。比は (秒+10) の幾何平均で、道筋が同じ (状態・節点数・目的値が一致し、どちらも打ち切りでない) 組と、pge が 1 回も働かない組は 1 と置く"""
import json, math, os, random, subprocess, sys
from pathlib import Path
D = Path(__file__).resolve().parent; M = D.parents[1]; O = D / os.environ.get("OUT", "std58.jsonl")
TH = os.environ.get("TH", "1"); TL = os.environ.get("TL", "60"); SEEDS = os.environ.get("SEEDS", "1").split(",")
P = sorted({j[0].split("__")[0] for j in json.load(open(M / "analysis/frac_20261226/jobs_oq_t1.json"))}); Q = tuple("__" + q if q else "" for q in os.environ.get("QS", ",q1,q2").split(","))
if os.environ.get("PS"): P = os.environ["PS"].split(",")
R = {(r["p"] + ("" if r.get("s", "1") == "1" else "@" + r["s"]), r["a"]): r for r in map(json.loads, open(O))} if O.exists() else {}
def one(p, a, sd):
    if (p + ("" if sd == "1" else "@" + sd), a) in R: return
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")} | dict(OPENBLAS_NUM_THREADS="1", PYTHONPATH=sys.argv[1], ENOMOTO_MIP_THREADS=TH, ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED=sd, ENOMOTO_MIP_PREGD=a)
    q = subprocess.run([sys.executable, str(M / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(M / f".miplib_cache/{p}.mps"), "--time-limit", TL, "--threads", TH], env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace", cwd="/")
    L = q.stdout.splitlines(); r = next((json.loads(l) for l in reversed(L) if l.startswith("{") and '"status"' in l), {"status": "crash"})
    r = dict(p=p, a=a, s=sd, fired=sum("PGECOUNT" in l for l in L), status=r["status"], nodes=r.get("nodes"), time=r.get("time"), obj=r.get("objective"))
    open(O, "a").write(json.dumps(r) + "\n"); print(r, flush=True)
def gm(x): return math.exp(sum(x) / len(x))
def tab():
    ok = lambda r: r["status"] in ("optimal", "infeasible"); t = lambda r: (r["time"] if ok(r) else float(TL)) + 10
    for (p, a), e in list(R.items()):
        if a == "pge" and e["fired"] == 0: R.setdefault((p, "pg"), e)  # 働かない組は道筋が同じなので既定を解いていない (FIRED=1)
    K = [(p, q) for p in P for q in Q if (p + q, "pg") in R and (p + q, "pge") in R]; lr = {}; raw = {}; ch = []
    for p, q in K:
        d, e = R[p + q, "pg"], R[p + q, "pge"]; raw[p, q] = math.log(t(e) / t(d))
        same = e["fired"] == 0 or (ok(d) and ok(e) and (d["nodes"], d["obj"]) == (e["nodes"], e["obj"]))
        lr[p, q] = 0.0 if same else raw[p, q]
        if not same: ch.append((lr[p, q], p + q, d, e))
        if ok(d) and ok(e) and abs(d["obj"] - e["obj"]) > 1e-5 * max(1, abs(d["obj"])): print("目的値の食い違い", p + q, d["obj"], e["obj"])
    rnd = random.Random(1)
    for name, S in [(q.strip("_") or "×1", (q,)) for q in Q] + [("全部", Q)]:
        k = [x for x in K if x[1] in S]; G = {}
        for x in k: G.setdefault(x[0], []).append(lr[x])
        g = list(G.values()); B = sorted(gm(sum(rnd.choices(g, k=len(g)), [])) for _ in range(2000))
        print(f"{name}: {len(k)} 本 比 {gm([lr[x] for x in k]):.3f} [{B[50]:.3f}, {B[1949]:.3f}] (そのままの秒 {gm([raw[x] for x in k]):.3f}) 解けた 既定 {sum(ok(R[p+q,'pg']) for p,q in k)} pge {sum(ok(R[p+q,'pge']) for p,q in k)} 働いた {sum(R[p+q,'pge']['fired']>0 for p,q in k)}")
    for x, p, d, e in sorted(ch, key=lambda c: c[0]): print(f"{math.exp(x):.2f} {p} 既定 {d['status']} {d['nodes']} {d['time']:.1f} {d['obj']} / pge {e['status']} {e['nodes']} {e['time']:.1f} {e['obj']} 働き {e['fired']}")
if sys.argv[1] == "tab": tab()
else:
    miss = [p + q for p in P for q in Q if not (M / f".miplib_cache/{p}{q}.mps").exists()]
    if miss: sys.exit("無い: " + " ".join(miss))
    for i, (sd, p) in enumerate((sd, p + q) for sd in SEEDS for p in P for q in Q):
        if os.environ.get("FIRED"):
            (M / f".miplib_cache/{p}.mps").read_bytes()  # いつも pge が先なので、ファイルの読み込みの遅れを pge に負わせない
            one(p, "pge", sd); e = next(r for r in map(json.loads, open(O)) if (r["p"], r["s"], r["a"]) == (p, sd, "pge"))
            if e["fired"]: one(p, "pg", sd)
            continue
        for a in (("pg", "pge") if i % 2 == 0 else ("pge", "pg")): one(p, a, sd)
    print("終わり")
