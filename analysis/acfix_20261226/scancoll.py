"""`ACFIX` の `w` (費用 0 の内点法を zrc × 根の LP の手間までにする) の確かめ (HEAD5 12-27、Ei45): 選びに使っていない問題で、根だけ (1T・種 1・
上限 600 秒・ノード 1 まで) を `ACFIX=d` と `ACFIX=dw` の 2 腕で回し、固定の数と中心の手間・秒を比べる。
python3 scancoll.py 結果.jsonl 作業木 [並べる数 (既定 2)] [腕 (既定 d,dw)] [組 (既定 coll、bench28 は benchmark の (2) と同じ 28 問を並べ替えずに、only:名前,名前_p1,… は直に指す)]。続きから回る。
問題: (1) MIPLIB 2017 collection の benchmark 以外 (analysis/coll2017_20261219 の 372 問) で、その def_t1 の根の LP の秒が 2 秒以上のもの、
(2) 働く 14 問と、固定 0 本で中心に 3 秒以上かかった benchmark の問題の並べ替え (analysis/frac_20261226/permute_mps.py の種 1)。
上限は手間で数えるので固定の数・手間は並べても変わらない。秒は目安。取ってきた MPS は使い終わりしだい消す。"""
import glob, gzip, json, os, re, subprocess, sys, threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; MAIN = D.parents[1]; OUT = Path(sys.argv[1]); WT = sys.argv[2]
sys.path.insert(0, WT + "/scripts"); import run_miplib_benchmark as rb  # noqa: E402
CACHE = MAIN / ".miplib_cache"; PERM = MAIN / ".miplib_cache/perm_acfixw"; PERM.mkdir(exist_ok=True)
rt = {}
for f in glob.glob(str(MAIN / "analysis/coll2017_20261219/res_s*.jsonl")):
    for l in open(f):
        r = json.loads(l)
        t = r["result"].get("root_lp_time") if r["cfg"] == "def_t1" else None
        if t is not None: rt[r["problem"]] = max(t, rt.get(r["problem"], 0.0))
P = [(p, None) for p, t in sorted(rt.items(), key=lambda x: -x[1]) if t >= 2.0]
S = [json.loads(l) for l in open(D / "scan240_tip.jsonl")]
work = [r["problem"] for r in S if any(c["fixed"] + c["tight"] > 0 for c in r["center"])]
slow0 = [r["problem"] for r in S if r["problem"] not in work and sum(c["sec"] for c in r["center"]) + sum(f["sec"] for f in r["fail"]) >= 3.0]
SET = sys.argv[5] if len(sys.argv) > 5 else "coll"
P = P + [(p, 1) for p in work + slow0] if SET == "coll" else [(p, None) for p in work + slow0]
if SET.startswith("only:"):  # only:名前,名前_p1,… で問題を直に指す
    P = [(x[:-3], 1) if x.endswith("_p1") else (x, None) for x in SET[5:].split(",")]
ARMS = {a: a for a in (sys.argv[4] if len(sys.argv) > 4 else "d,dw").split(",")}
done = {(r["problem"], r["perm"], r["arm"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
(D / "logs_scoll").mkdir(exist_ok=True); lk = threading.Lock()
PAT = re.compile(r"ACFIX=d: LP bounds global (\w+), dual (\w+), -L (\S+); fixed (\d+) .*? and (\d+) at .*?tightened (\d+)\+(\d+) \(newly fixed (\d+), .*?work ([\d.]+), ([\d.]+)s\)")
FAIL = re.compile(r"ACFIX=d: the zero-cost IPM failed \(work ([\d.]+), (?:cap \S+, )?([\d.]+)s\)")
TRJ = re.compile(r"ACFIX=k: best F (\d+) at it (\d+), final (\S+), iters (\d+); trajectory it:F:work(?::q:g(?::E)?)? (.*)")
NINF = re.compile(r"ACFIX=f: free structural columns with an infinite bound (\d+) \(integer (\d+)\)")
INF2 = re.compile(r"ACFIX=f: free structural columns with infinite bounds: both sides (\d+), one side (\d+); both sides even with the derived bounds (\d+)")
K2 = re.compile(r"ACFIX=k2: last iterate: LP bounds: (.*); with the derived bounds: (.*)")
K3 = re.compile(r"ACFIX=k3: (.*)")
ESTOP = re.compile(r"ACFIX=e: free (\S+), p_before (\S+), t_before (\S+), best F (\d+) at it (\d+), stopped (.*)")
CAP = re.compile(r"ACFIX=w: zrc (\S+), root LP work (\S+), cap (\S+), IPM work (\S+) \(stopped by the cap (\w+)\)")
def go(job):
    (p, perm), arm = job
    if (p, perm, arm) in done: return
    had = (CACHE / f"{p}.mps").exists()
    try: mps = rb.fetch(p, CACHE)
    except Exception as x: print(p, "取れない", x, flush=True); return
    src = mps
    if perm is not None:
        src = PERM / f"{p}_p{perm}.mps"
        with lk:
            if not src.exists(): subprocess.run([sys.executable, "-I", str(MAIN / "analysis/frac_20261226/permute_mps.py"), str(mps), str(src), str(perm)], check=True)
    e = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    e.update(OPENBLAS_NUM_THREADS="1", ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_THREADS="1", ENOMOTO_MIP_NODE_LIMIT="1", ENOMOTO_MIP_HO4_ACFIX=ARMS[arm], PYTHONPATH=WT + "/python")
    try: r = subprocess.run([sys.executable, WT + "/scripts/run_miplib_benchmark.py", "--worker-ours", str(src), "--time-limit", "600", "--threads", "1"], env=e, capture_output=True, text=True, timeout=900, cwd="/"); t = r.stdout + "\n" + r.stderr
    except subprocess.TimeoutExpired as x: t = "TIMEOUT\n" + (x.stdout or b"").decode() + (x.stderr or b"").decode()
    tag = f"{p}{'' if perm is None else f'_p{perm}'}_{arm}"
    with gzip.open(D / f"logs_scoll/{tag}.log.gz", "wt") as f: f.write(t)
    res = next((json.loads(l) for l in t.splitlines() if l.startswith('{"status"')), {"status": "crash/timeout"})
    c = [{"same": a[0], "dual": a[1], "gap": a[2], "fixed": int(a[3]) + int(a[4]), "tight": int(a[5]) + int(a[6]), "newly": int(a[7]), "work": float(a[8]), "sec": float(a[9])} for a in PAT.findall(t)]
    fl = [{"work": float(a), "sec": float(b)} for a, b in FAIL.findall(t)]
    cap = [{"zrc": float(a[0]), "lp_work": float(a[1]), "cap": float(a[2]), "work": float(a[3]), "hit": a[4] == "true"} for a in CAP.findall(t)]
    zrc = re.findall(r"basic \+ zero reduced cost / rows ([\d.]+)", t)
    row = {"problem": p, "perm": perm, "arm": arm, "status": res["status"], "time": res.get("time"), "root_lp_time": res.get("root_lp_time"), "center": c, "fail": fl, "cap": cap, "ninf": [[int(a), int(b)] for a, b in NINF.findall(t)], "inf2": [[int(x) for x in a] for a in INF2.findall(t)], "k2": [list(a) for a in K2.findall(t)], "k3": K3.findall(t), "e": [list(a) for a in ESTOP.findall(t)], "zrc_log": [float(z) for z in zrc[:1]], "traj": [{"best": int(a[0]), "at": int(a[1]), "final": a[2], "iters": int(a[3]), "tr": [[float(v) for v in x.split(":")] for x in a[4].split()]} for a in TRJ.findall(t)]}
    with lk:
        with open(OUT, "a") as f: f.write(json.dumps(row) + "\n")
    print(tag, row["status"], row["time"], "中心", [(a["fixed"], a["tight"], a["sec"]) for a in c], "失敗", [a["sec"] for a in fl], "上限", [(a["cap"], a["work"], a["hit"]) for a in cap], "推移", [(a["best"], a["at"], a["iters"]) for a in row["traj"]], flush=True)
    with lk:
        done.add((p, perm, arm))
        if not had and not any((j[0][0], j[0][1], j[1]) not in done for j in JOBS if j[0][0] == p): mps.unlink(missing_ok=True)
JOBS = [(q, a) for q in P for a in ARMS]
if __name__ == "__main__":
    print("問題", len(P), "(collection", sum(1 for q in P if q[1] is None), "・並べ替え", sum(1 for q in P if q[1] is not None), ")、回", len(JOBS), flush=True)
    with ThreadPoolExecutor(int(sys.argv[3]) if len(sys.argv) > 3 else 2) as ex: list(ex.map(go, JOBS))
    print("済み", sum(1 for _ in open(OUT)), "/", len(JOBS))
