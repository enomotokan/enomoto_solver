"""根の LP が終わる前の磨き (研磨の LP) の秒・反復と、根の LP の秒を並べる: python preroot.py <出力.jsonl> <並列数> <秒> [札=環境変数,...]
対象は rel240f (1T・種 1) で根の LP の終わりより前 (+1 秒) に解があり、根の LP が 1 秒以上か終わらない問題のうち、連続列があるもの。
根の LP の終わりの行が出たら止める。並列で回すので秒は目安 (磨きと根の LP の比を見る)。"""
import gzip, json, os, re, signal, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; WT = D.parents[1]; sys.path.insert(0, str(WT / "scripts"))
from run_miplib_benchmark import fetch
OUT, NP, TL = Path(sys.argv[1]), int(sys.argv[2]), float(sys.argv[3])
LG = D / "logs"; LG.mkdir(exist_ok=True)
C = []
for l in (WT / "analysis/rel240f_20261223/res_s1.jsonl").parent.glob("res_s?.jsonl"):
    for r in map(json.loads, open(l)):
        if r["cfg"] == "def_t1" and r["seed"] == 1:
            v = r["result"]; fs, rt = v.get("first_solution_time"), v.get("root_lp_time")
            if fs is not None and ((rt is None and v["status"] != "optimal") or (rt is not None and rt >= 1 and fs <= rt + 1)): C.append((r["problem"], fs, rt))
done = {r["problem"] for r in map(json.loads, open(OUT))} if OUT.exists() else set()
def ncont(path):
    """連続列の数 (MPS の INTORG の外の列)"""
    c, i, sec = set(), False, ""
    for l in open(path):
        if l[0] not in " \t": sec = l.split()[0]; continue
        if sec == "COLUMNS":
            if "'MARKER'" in l: i = "INTORG" in l; continue
            if not i: c.add(l.split()[0])
        elif sec == "BOUNDS" and l.split()[0] in ("BV", "LI", "UI"): c.discard(l.split()[2])
    return len(c)
def one(x):
    n, fs, rt = x
    if n in done: return
    try: mps = fetch(n, WT / ".miplib_cache")
    except Exception as e: row = dict(problem=n, err=repr(e)); mps = None
    if mps is not None:
        k = ncont(mps); row = dict(problem=n, ncont=k, rel240f_first=fs, rel240f_root=rt)
        if k:
            env = {a: b for a, b in os.environ.items() if not a.startswith("ENOMOTO_")}
            env.update(OPENBLAS_NUM_THREADS="1", ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_POLISH_STATS="v")
            p = subprocess.Popen([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(TL), "--threads", "1"],
                                 stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env, text=True, errors="replace", start_new_session=True)
            pol, inc, st, end, L = [], 0, None, None, []
            for l in p.stdout:
                L.append(l)
                if m := re.match(r"MIP: POLISH_WARM: (\w+).*? (\d+) iters ([\d.]+)s(?: z (\S+) -> (\S+) viol (\S+) -> (\S+))?", l): pol.append(m.groups())
                inc += "new incumbent" in l
                if m := re.search(r"solving the root LP \(([\d.]+)s\)", l): st = float(m[1])
                if m := re.match(r"MIP: root LP \S+ \((\d+) iters, ([\d.]+)s\)", l):
                    end = (int(m[1]), float(m[2])); os.killpg(p.pid, signal.SIGKILL); break
            p.wait()
            with gzip.open(LG / f"pre_{n}.log.gz", "wt") as f: f.writelines(L)
            row.update(polish=pol, polish_s=sum(float(q[2]) for q in pol), polish_it=sum(int(q[1]) for q in pol), incumbents=inc, root_start=st, root_end=end)
    with open(OUT, "a") as f: f.write(json.dumps(row) + "\n")
    print(row, flush=True)
with ThreadPoolExecutor(NP) as ex: list(ex.map(one, sorted(C, key=lambda x: x[2] or 1e9)))
