"""道筋の違いの元の値を、木の初めまでの走で見分ける: python3 early.py res.jsonl 作業木 → 表。1T、時間の上限は 300 秒のまま、問題ごとの秒で自分の子を止める。
比べるのは秒を除いた「sub-MIP の結果の行」と「ノード数の行」と、解けたときの結果 (後で止まった分は前から同じ所まで)。既定は 2 回走らせて揺れを見る。"""
import json, os, re, subprocess, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; MAIN = D.parents[1]; OUT, WT = sys.argv[1], Path(sys.argv[2])
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
V = "pstk,clqlit,clqext,peqr,pwork,forceq,orbr,orbc,repw,prrmax,rmgap,rmmult,rinsf,nrlow,sfnb,topass,wcro,wcrrc,lmr,alns,opt,roppass,fp3".split(",")
P = [("dano3_5", 1, 120), ("germanrr", 1, 100), ("blp-ar98", 3, 100), ("gen-ip054", 4, 60), ("neos-1456979", 3, 45), ("swath3", 1, 45), ("csched007", 1, 30), ("irp", 1, 60), ("neos8", 3, 60)]
SUB = re.compile(r"sub-MIP: (\d+) free columns of (\d+), status (\w+), nodes (\d+), objective (.*?), bound (\S+), [\d.]+s, (\d+) LP iter.*? prop (\d+)")
NOD = re.compile(r"nodes\s+(\d+) open\s+(\d+) lb (\S+) ub (\S+) lp_iters (\d+) sb_iters (\d+).*?heur_iters (\d+)")
def one(j):
    (p, s, w), v = j; mps = rb.fetch(p, MAIN / ".miplib_cache")
    env = {k: x for k, x in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=str(WT / "python"), ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED=str(s), ENOMOTO_MIP_THREADS="1")
    if v[:3] != "def": env["ENOMOTO_MIP_NOCONST"] = v
    with tempfile.TemporaryFile("w+") as o, tempfile.TemporaryFile("w+") as e:
        t0 = time.time(); q = subprocess.Popen([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", "300", "--threads", "1"], env=env, stdout=o, stderr=e, cwd="/")
        try: q.wait(w)
        except subprocess.TimeoutExpired: q.kill(); q.wait()
        o.seek(0); e.seek(0); r = next((json.loads(l) for l in o.read().splitlines()[::-1] if l.startswith("{")), None); t = e.read()
    sub = [list(m.groups()) for m in SUB.finditer(t)]; nod = {}
    for m in NOD.finditer(t): nod.setdefault(m[1], list(m.groups()[1:]))
    x = {"problem": p, "seed": s, "mark": v, "wall": round(time.time() - t0, 1), "sub": sub, "nod": nod, "res": r and {k: r.get(k) for k in ("status", "nodes", "objective", "root_bound", "time")}}
    open(OUT, "a").write(json.dumps(x) + "\n")
if __name__ == "__main__":
    if not os.path.exists(OUT):
        jobs = [(p, v) for p in P for v in ["def", "def2"] + V]
        with ThreadPoolExecutor(4) as ex: list(ex.map(one, jobs))
    R = {(r["problem"], r["mark"]): r for r in map(json.loads, open(OUT))}
    for p, s, w in P:
        d = R[p, "def"]; o = []
        for v in ["def2"] + V:
            r = R[p, v]; n = min(len(d["sub"]), len(r["sub"])); c = d["nod"].keys() & r["nod"].keys(); why = []
            if (i := next((i for i in range(n) if d["sub"][i] != r["sub"][i]), None)) is not None: why.append(f"sub{i} {d['sub'][i]}→{r['sub'][i]}")
            if b := sorted((int(k) for k in c if d["nod"][k] != r["nod"][k])): why.append(f"node{b[0]} {d['nod'][str(b[0])]}→{r['nod'][str(b[0])]}")
            if d["res"] and r["res"] and any(d["res"][k] != r["res"][k] for k in ("nodes", "objective", "root_bound")): why.append(f"res {d['res']}→{r['res']}")
            if d["res"] and r["res"]: why and why.append("") or abs(r["res"]["time"] - d["res"]["time"]) > .5 * d["res"]["time"] and why.append(f"秒 {d['res']['time']:.1f}→{r['res']['time']:.1f}")
            if why: o.append(f"  {v}: " + " | ".join(why))
        print(f"{p} s{s} (sub {len(d['sub'])}、node 行 {len(d['nod'])}): 違う {len(o)}\n" + "\n".join(o))
