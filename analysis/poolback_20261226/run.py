"""POOLBACK の比べ (直列、同じ (問題, 種) の腕を続けて、順番は種ごとに入れ替え)。python3 run.py 作業木 スレッド 上限の秒 種の列 腕の列 問題の列 → res.jsonl・logs/ (済みは飛ばす)
nice・ENOMOTO_* は渡さない。ログの冗長出力は両方の腕で入れる。"""
import glob, gzip, json, os, re, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; R = D.parents[1]; WT, TH, TL = sys.argv[1], sys.argv[2], sys.argv[3]; SD, AR, PB = (a.split(",") for a in sys.argv[4:7]); (D / "logs").mkdir(exist_ok=True)
ENV = {"def": {}, "a": {"ENOMOTO_MIP_POOLBACK": "a"}, "aw": {"ENOMOTO_MIP_POOLBACK": "aw"}, "r": {"ENOMOTO_MIP_POOLBACK": "r"}, "ar": {"ENOMOTO_MIP_POOLBACK": "ar"}}; OUT = D / os.environ.get("PB_OUT", "res.jsonl")
done = {(r["p"], r["s"], r["th"], r["arm"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
T0 = time.time()
for s in SD:
    for pb in PB:
        if time.time() - T0 > float(os.environ.get("PB_STOP", "1e9")): sys.exit("区切り")  # (問題, 種) の途中では止めない
        for a in (AR if int(s) % 2 else AR[::-1]):
            if (pb, int(s), int(TH), a) in done: continue
            f = glob.glob(f"{R}/.miplib_cache/{pb}.mps*")[0]; env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
            env.update(ENV[a], OPENBLAS_NUM_THREADS="1", PYTHONPATH=f"{WT}/python", ENOMOTO_T_MIP_SEED=s, ENOMOTO_MIP_THREADS=TH, ENOMOTO_MIP_LOG="1"); t = time.time()
            q = subprocess.run([sys.executable, f"{R}/scripts/run_miplib_benchmark.py", "--worker-ours", f, "--time-limit", TL, "--threads", TH], env=env, capture_output=True, text=True, errors="replace"); w = time.time() - t; e = q.stderr
            gzip.open(D / "logs" / f"{pb}_s{s}_t{TH}_{a}.log.gz", "wt").write(e)
            res = next((json.loads(l) for l in reversed(q.stdout.splitlines()) if l.startswith("{")), {}); loop = re.findall(r"cut loop done: .*?(\d+) in LP.*obj (\S+) -> (\S+)", e); pbk = re.findall(r"POOLBACK a: restarts (\d+) stop \((.*?)\): (\d+) rounds, (\d+) cuts, obj (\S+) -> (\S+), (\d+) LP iters, work (\S+) of the limit (\S+), LP rows (\d+) \((\S+)s\)", e)
            st = re.findall(r"nodes +(\d+) open.*lp_iters (\d+) sb_iters (\d+).*lp_rows (\d+)", e); r = dict(p=pb, s=int(s), th=int(TH), arm=a, tl=float(TL), wall=round(w, 2), **{k: res.get(k) for k in ("status", "objective", "bound", "nodes", "time", "root_bound")}, loop=loop[:1], pb=pbk[:6], npb=len(pbk), last=st[-1] if st else None, rc=q.returncode)
            print({k: r[k] for k in ("p", "s", "arm", "status", "time", "nodes", "bound", "objective")}, r["pb"][:1], flush=True); open(OUT, "a").write(json.dumps(r) + "\n")
