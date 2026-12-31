"""直列の計測: python3 run.py <作業木> <札> <秒> <腕,...> <スレッド,...> <種,...> 問題... → res_<札>.jsonl と logs/。
腕は 0 (既定) か 1 (ENOMOTO_MIP_ZEROCOL=1) か、NAME=値[+NAME=値]。種は 1..3 か q1・q2 (行と列の並べ替え、両腕とも ENOMOTO_MIP_REORDER=0)。済んだ走は飛ばす。相対ギャップ 1e-4。"""
import atexit, gzip, json, os, re, subprocess, sys
from pathlib import Path
D = Path(__file__).resolve().parent; R = D.parents[1]; WT = Path(sys.argv[1]).resolve(); tag, TL = sys.argv[2], sys.argv[3]
arms, ths, seeds = (a.split(",") for a in sys.argv[4:7]); (D / "logs").mkdir(exist_ok=True)
MK = Path(subprocess.run(["git", "-C", str(D), "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip()) / "measuring"
MK.write_text(f"pid {os.getpid()}\nwhat zerocol run {tag}\n"); atexit.register(lambda: MK.unlink(missing_ok=True))
out = D / f"res_{tag}.jsonl"; done = {tuple(json.loads(l)["key"]) for l in open(out)} if out.exists() else set()
base = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")} | dict(OPENBLAS_NUM_THREADS="1", PYTHONPATH=str(WT / "python"), ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_REL_GAP="1e-4")
for sd in seeds:
    for i, p in enumerate(sys.argv[7:]):
        f = next((R / ".miplib_cache").glob(p + ".mps*"))
        for th in ths:
            for a in (arms if i % 2 == 0 else arms[::-1]):
                if (p, th, sd, a) in done: continue
                env = base | dict(ENOMOTO_MIP_THREADS=th)
                if sd[0] == "q":
                    q = Path(os.environ["QDIR"]) / f"{p}.{sd}.mps"
                    f1 = q; env |= dict(ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_REORDER="0")
                else:
                    f1 = f; env["ENOMOTO_T_MIP_SEED"] = sd
                if a == "1": env["ENOMOTO_MIP_ZEROCOL"] = "1"
                elif a != "0": env |= dict(x.split("=", 1) for x in a.split("+"))
                q = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(f1), "--time-limit", TL, "--threads", th], env=env, capture_output=True, text=True, errors="replace", cwd="/")
                r = next((json.loads(l) for l in reversed(q.stdout.splitlines()) if l.startswith("{")), dict(status="crash", rc=q.returncode))
                txt = q.stdout + q.stderr
                with gzip.open(D / "logs" / f"{tag}_{p}_{th}_{sd}_{re.sub(r'[^A-Za-z0-9]+', '-', a)}.log.gz", "wt") as g: g.write(txt)
                z = [l[14:] for l in txt.splitlines() if "ZEROCOL" in l]
                open(out, "a").write(json.dumps(dict(key=[p, th, sd, a], tl=float(TL), result=r, z=z)) + "\n")
                print(p, th, sd, a, *(r.get(k) for k in ("status", "time", "objective", "bound", "nodes")), *z[:1], flush=True)
