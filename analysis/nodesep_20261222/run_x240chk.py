"""x240 A で差の大きかった 3 問の確かめ (HEAD5 の依頼 2026-12-22、JCST)。run_x240.py の写し。
使い方: python3 run_x240chk.py <版の作業木> [出力 jsonl (既定 res_x240chk_JCST.jsonl)]
- irp: 種 1 で def/fn を交互に 3 回ずつ (rep 1..3)。ノードが同じ 3 なのに 18.7→33.2 秒だったので、台の揺れか含意が増えた手間かを見る。
- neos-2978193-inde・istanbul-no-cutoff: 種 2・3 で def/fn。
- 1T・600 秒、ログは logs_x240chk/<問題>_s<種>_t1_<腕>_r<回>.log.gz。ほかは run_x240.py と同じ。"""
import atexit, gzip, json, os, re, signal, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; MAIN = D.parents[1]
HAND = None
if "--hand" in sys.argv:
    i = sys.argv.index("--hand"); HAND = sys.argv[i + 1]; del sys.argv[i:i + 2]
WT = Path(sys.argv[1]).resolve()
PART = "chk"
OUT = Path(sys.argv[2]) if len(sys.argv) > 2 else D / "res_x240chk_JCST.jsonl"
LOGS = D / "logs_x240chk"; LOGS.mkdir(exist_ok=True)
sys.path.insert(0, str(WT / "scripts")); sys.path.insert(0, str(MAIN / "analysis/cbcimpl_20261029"))
import run_miplib_benchmark as rb  # noqa: E402
import probs  # noqa: E402
ARMS = {"def": {}, "fn": {"ENOMOTO_MIP_PRBSIMPLE": "fn"}}
TL = 600
JOBS = [("irp", 1, a, r) for r in (1, 2, 3) for a in ("def", "fn")] + [(p, s, a, 1) for p in ("neos-2978193-inde", "istanbul-no-cutoff") for s in (2, 3) for a in ("def", "fn")]
CACHE = MAIN / ".miplib_cache"
commit = subprocess.run(["git", "-C", str(WT), "rev-parse", "--short=10", "HEAD"], capture_output=True, text=True).stdout.strip()
dirty = subprocess.run(["git", "-C", str(WT), "status", "--porcelain", "--", "src", "python", "Cargo.toml", "Cargo.lock"], capture_output=True, text=True).stdout.strip()
assert not dirty, f"版の作業木に未コミットの変更: {dirty}"
GITDIR = Path(subprocess.run(["git", "-C", str(MAIN), "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip())
MARKS = {GITDIR / "measuring", Path(subprocess.run(["git", "-C", str(WT), "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip()) / "measuring"}
for m in MARKS:
    m.write_text(f"pid {os.getpid()}\nwhat nodesep x240 {PART} (JCST)\nstart {time.strftime('%Y-%m-%d %H:%M:%S')}\n")


def _unmark(*_):
    for m in MARKS:
        try:
            if m.exists() and m.read_text().startswith(f"pid {os.getpid()}\n"): m.unlink()
        except OSError: pass
atexit.register(_unmark); signal.signal(signal.SIGTERM, lambda *a: sys.exit(143))
CPU = next((l.split(":", 1)[1].strip() for l in open("/proc/cpuinfo") if l.startswith("model name")), "?")
done = {(r["problem"], r["seed"], r["arm"], r["rep"]) for r in map(json.loads, open(OUT)) if r["result"].get("status") != "crash"} if OUT.exists() else set()
print("版", commit, "作業木", WT, "残り", sum(j not in done for j in JOBS), flush=True)
RE_T = re.compile(r"^\[\s*([0-9.]+)\] ")
RE_IMPL = re.compile(r"PRELCG P: probing by the LCG engine: .*?, (\d+) implied bounds")
RE_VB = re.compile(r"MIP: VB_IMPL: (\d+) variable bounds from (\d+) probing implications")
RE_SPR = re.compile(r"SEPPROF (.+?) rounds (\d+) \(ms/round\)")
RE_IB = re.compile(r" implbd ([0-9.]+)/([0-9.]+) \(face ([0-9.]+)/([0-9.]+)")

for p, SEED, arm, rep in JOBS:
    if True:
        if (p, SEED, arm, rep) in done:
            continue
        mps = rb.fetch(p, CACHE)
        env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
        env.update(PYTHONPATH=str(WT / "python"), OPENBLAS_NUM_THREADS="1", ENOMOTO_T_MIP_SEED=str(SEED), ENOMOTO_MIP_LOG="1",
                   ENOMOTO_MIP_DEBUG_SEPPROF="1", **ARMS[arm])
        t0 = time.time()
        pr = subprocess.Popen([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(TL), "--threads", "1"],
                              cwd="/", env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        pre = None; impl = []; vb = []; spr = []; tag = None; rounds = None
        with gzip.open(LOGS / f"{p}_s{SEED}_t1_{arm}_r{rep}.log.gz", "wt") as f:
            for l in pr.stderr:
                el = time.time() - t0
                f.write(f"[{el:8.2f}] {l}")
                if pre is None and l.startswith("MIP: solving the root LP"): pre = round(el, 2)
                m = RE_IMPL.search(l)
                if m: impl.append(int(m.group(1)))
                m = RE_VB.search(l)
                if m: vb.append([int(m.group(1)), int(m.group(2))])
                m = RE_SPR.match(l)
                if m: tag, rounds = m.group(1), int(m.group(2))
                if "cands/chosen per round:" in l and l.startswith("SEPPROF"):
                    m = RE_IB.search(l)
                    spr.append({"tag": tag, "rounds": rounds, "implbd": [float(x) for x in m.groups()] if m else None})
        out = pr.stdout.read(); pr.wait()
        js = [l for l in out.splitlines() if l.startswith("{")]
        res = json.loads(js[-1]) if js else {"status": "crash", "rc": pr.returncode}
        res.pop("x", None); res.pop("trace", None)
        row = {"problem": p, "arm": arm, "seed": SEED, "rep": rep, "threads": 1, "tl": TL, "commit": commit, "cpu": CPU, "result": res, "presolve_s": pre,
               "implied": impl, "vb_impl": vb, "sepprof": spr, "wall": round(time.time() - t0, 1), "at": time.strftime("%m-%d %H:%M:%S")}
        with open(OUT, "a") as fo:
            fo.write(json.dumps(row) + "\n")
        print(p, SEED, arm, rep, res.get("status"), res.get("time"), res.get("nodes"), res.get("root_bound"), pre, impl[-1:] if impl else None, vb, flush=True)
print("all-done")
