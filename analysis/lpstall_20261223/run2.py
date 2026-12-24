"""=2 (照合落ちで進まない求解だけ入にする形) の計測: python3 run2.py 結果.jsonl 作業木 MPS の置き場 上限秒 種,... 問題,...|p58|coll both|on
直列、1T。both は同じ (問題, 種) の切・=2 を続けて回し、順は組ごとに入れ替える。on は =2 だけ (切は同じ版の前の結果と比べる)。続きから回る。計測中の印を置く"""
import atexit, json, os, re, signal, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; MAIN = D.parents[1]
OUT, WT, INST, TL, SEEDS, BOTH = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]), sys.argv[4], sys.argv[5].split(","), sys.argv[7] == "both"
P = {"p58": lambda: json.loads((MAIN / "analysis/lcggain_20261208/p58.json").read_text()), "coll": lambda: [p for v in json.loads((D / "coll/pick.json").read_text()).values() for p in v]}.get(sys.argv[6], lambda: sys.argv[6].split(","))()
MARK = Path(subprocess.run(["git", "-C", str(MAIN), "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip()) / "measuring"
MARK.write_text(f"pid {os.getpid()}\nwhat pricedrop2 {OUT.name}\nstart {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
atexit.register(lambda: MARK.unlink(missing_ok=True)); signal.signal(signal.SIGTERM, lambda *a: sys.exit(143))
env0 = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
env0.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=str(WT / "python"), ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_THREADS="1")
done = {(r["problem"], str(r["seed"]), r["arm"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
for si, s in enumerate(SEEDS):
    for i, p in enumerate(P):
        for arm in ((("on", "off") if (i + si) % 2 else ("off", "on")) if BOTH else ("on",)):
            if (p, s, arm) in done: continue
            env = dict(env0, ENOMOTO_T_MIP_SEED=s, **({"ENOMOTO_T_PRICE_DROP": "2"} if arm == "on" else {}))
            pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(INST / f"{p}.mps.gz"), "--time-limit", TL, "--threads", "1"], env=env, capture_output=True, text=True, cwd="/")
            res = next((json.loads(l) for l in reversed(pr.stdout.strip().splitlines()) if l.startswith("{")), {"status": "crash", "rc": pr.returncode})
            num = lambda pat: (lambda m: m and [int(x) for x in re.findall(r"\d+", m.group(0))])(re.search(pat, pr.stderr))
            r = {"problem": p, "seed": int(s), "arm": arm, "tl": int(TL), "fired": num(r"PRICEDROP fired: .*"), "pd": num(r"PRICEDROP: .*"),
                 "it": num(r"RANGECHK: dual simplex iterations \d+ \(polish calls \d+, polish iterations \d+"), "at": time.strftime("%m-%d %H:%M"), **{x: res.get(x) for x in ("status", "objective", "bound", "nodes", "time")}}
            with open(OUT, "a") as f: f.write(json.dumps(r) + "\n")
            print(p, s, arm, r["status"], r["time"], r["fired"], flush=True)
