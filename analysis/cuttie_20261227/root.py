"""CUTTIE の数え (根だけ): python3 root.py python の置き場 出力.jsonl 並列 秒の上限 形(o,a,b,c) 並び(x1,q1,q2) 問題... (@P58 で sets.json の p58)
根のカットのループの終わりで止め、上位の同点の割合 (0 回目)、各ラウンドの下界、終わりの下界を残す。続きから回る。1T・種 1。秒は並列なので比べない"""
import json, os, re, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
R = Path("/home/user/enomoto_solver"); sys.path.insert(0, str(R / "scripts"))
import run_miplib_benchmark as rb
py, out, par, lim = sys.argv[1], Path(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4])
sets = json.load(open(R / "analysis/pairrow_20261225/sets.json"))
P = [q for a in sys.argv[7:] for q in (sets[a[1:].lower()] if a[0] == "@" else [a])]
C = R / ".miplib_cache"
done = {(d["p"], d["v"], d["arm"]) for d in map(json.loads, open(out))} if out.exists() else set()
def mps(p, v):
    f = Path(rb.fetch(p, C))
    if v == "x1": return f
    g = C / f"{p}__{v}.mps"
    if not g.exists():
        t = g.with_suffix(".tmp"); subprocess.run([sys.executable, "-I", str(R / "analysis/frac_20261226/permute_mps.py"), str(f), str(t), v[1:]], check=True, capture_output=True); t.rename(g)
    return g
def one(j):
    p, v, arm = j
    env = {k: x for k, x in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=py, ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_THREADS="1", ENOMOTO_MIP_DIAG_CUTTIE="stop")
    if arm != "o": env["ENOMOTO_MIP_CUTTIE"] = arm
    t = time.time()
    try:
        q = subprocess.run([sys.executable, str(R / "analysis/viagg_20261226/one.py"), str(mps(p, v)), str(lim)], env=env, cwd=R, capture_output=True, text=True, errors="replace", timeout=lim + 300)
        log, rc = q.stdout + q.stderr, q.returncode
    except subprocess.TimeoutExpired as e:
        log, rc = (e.stderr or b"").decode(errors="replace"), "timeout"
    L = log.splitlines()
    root = re.findall(r"MIP: root LP (-?[0-9.]+e\S+)", log); end = re.findall(r"^CUTTIEEND (\S+) (\S+)", log, re.M)
    d = dict(p=p, v=v, arm=arm, rc=rc, root=float(root[0]) if root else None, st=end[0][0] if end else None, end=float(end[0][1]) if end else None,
             rounds=[[int(a), int(b), float(c)] for a, b, c in re.findall(r"^MIP: cut round (\d+): (\d+) cuts.*?obj (\S+)", log, re.M)],
             tie=[l[11:] for l in L if l.startswith("CUTTIEDIAG ")][:60], done=[l for l in L if l.startswith("DONE")], wall=round(time.time() - t, 1))
    if not end and not d["done"]: d["tail"] = log[-300:]
    with open(out, "a") as f: f.write(json.dumps(d, ensure_ascii=False) + "\n")
J = [(p, v, a) for v in sys.argv[6].split(",") for p in dict.fromkeys(P) for a in sys.argv[5].split(",") if (p, v, a) not in done]
# 並べ替えたファイルは先に 1 つずつ作る
for p, v in dict.fromkeys((p, v) for p, v, _ in J): mps(p, v)
with ThreadPoolExecutor(par) as ex: list(ex.map(one, J))
