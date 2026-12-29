"""TREEEDGE の計測: python3 run.py 出力.jsonl スレッド 秒 組[,組] 写し[,写し] 種[,種] [札の値=1] (続きから)
組 = eff (enumrel の D が効いた 14 問)・harm (LEARN2 の p で大きく遅くなった 3 問)・p58・問題の名前。写し = 0 (元のまま)・q1・q2 (permute_mps.py)。
1 回ずつ直列に、問題 → 写し → 種の順で切と入を続けて回す (先に回す方は組ごとに入れ替える)。計測中の印を置く。"""
import json, os, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; WT = D.parents[1]; C = WT / ".miplib_cache"
out, th, tl, sets, perms, seeds, *v = sys.argv[1:]; val = (v or ["1"])[0]; O = D / out
P = {"eff": "atlanta-ip bnatt500 brazil3 mzzv11 neos-3216931-puriri neos-5195221-niemur net12 ns1830653 p0201 peg-solitaire-a3 rd-rplusc-21 rocII-5-11 traininstance2 wachplan".split(),
     "harm": ["bnatt400", "bnatt500", "chromaticindex512-7"], "p58": json.loads((D.parent / "rltcount_20261228/problems.json").read_text()).get("p58", [])}
names = list(dict.fromkeys(n for s in sets.split(",") for n in P.get(s, [s])))
done = {tuple(json.loads(s)[k] for k in ("problem", "perm", "seed", "arm")) for s in open(O)} if O.exists() else set()
M = Path(subprocess.check_output(["git", "rev-parse", "--absolute-git-dir"], cwd=WT, text=True).strip()) / "measuring"; M.write_text(f"pid {os.getpid()}\nwhat treeedge\n")
try:
    k = 0
    for sd in seeds.split(","):
        for n in names:
            for q in perms.split(","):
                k += 1; f = C / f"{n}.mps" if q == "0" else C / "perm" / f"{n}_{q}.mps"
                for arm in (["off", "on"] if k % 2 else ["on", "off"]):
                    if (n, q, sd, arm) in done: continue
                    e = dict(os.environ, PYTHONPATH=str(WT / "python"), OPENBLAS_NUM_THREADS="1", ENOMOTO_T_MIP_SEED=sd, ENOMOTO_MIP_LOG="1"); e.pop("ENOMOTO_MIP_TREEEDGE", None)
                    if arm == "on": e["ENOMOTO_MIP_TREEEDGE"] = val
                    r = subprocess.run([sys.executable, str(D.parent / "rel240g_20261228/worker.py"), "ours", str(f), tl, th, "1e-4"], cwd="/", env=e, capture_output=True, text=True, errors="replace")
                    L = r.stdout.strip().splitlines(); d = json.loads(L[-1]) if L and L[-1].startswith("{") else dict(status="crash", rc=r.returncode, time=float(tl))
                    te = [s[5:] for s in r.stderr.splitlines() if "TREEEDGE:" in s]
                    d = dict(problem=n, perm=q, seed=sd, arm=arm, threads=th, **d, te=te[-1] if te else None, panic="panicked" in r.stderr)
                    with open(O, "a") as g: g.write(json.dumps(d) + "\n")
                    print(n, q, sd, arm, d["status"], round(d["time"], 1), d.get("nodes"), d.get("objective"), flush=True)
finally: M.unlink(missing_ok=True)
