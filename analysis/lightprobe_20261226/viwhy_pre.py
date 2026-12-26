"""診断用の作業木 (viwhy.patch) で、前処理だけを VIWHY=0・k・kp・kp+PREMARG の g なし で走らせ、終わりの大きさ・固定を比べる。python3 viwhy_pre.py 作業木 出力先 問題 → viwhy_pre.jsonl"""
import json, os, re, subprocess, sys
from pathlib import Path
sys.path.insert(0, "/home/user/enomoto_solver/scripts"); import run_miplib_benchmark as rb
WT, O, P = sys.argv[1], Path(sys.argv[2]), sys.argv[3]
for nm, e in (("0", {}), ("k", {}), ("kp", {}), ("kpg", {"ENOMOTO_MIP_PREMARG": "rdcvsp"})):
    f = O / f"{P}.{nm}.edges"; g = O / f"{P}.{nm}.pre3.mps"; env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=WT + "/python", ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_THREADS="1", ENOMOTO_MIP_DIAG_PREDUMP=str(f), ENOMOTO_MIP_DEBUG_DUMP_PRESOLVED3=str(g), ENOMOTO_MIP_VIWHY=nm[:2], **e)
    try: r = subprocess.run([sys.executable, WT + "/scripts/run_miplib_benchmark.py", "--worker-ours", str(rb.fetch(P, Path("/home/user/enomoto_solver/.miplib_cache"))), "--time-limit", "600", "--threads", "1"], env=env, cwd=WT, capture_output=True, text=True, timeout=900); t = r.stdout + r.stderr
    except subprocess.TimeoutExpired: t = ""
    d = dict(p=P, arm=nm, secs=(re.findall(r"presolve finished in ([\d.]+)s", t) or [None])[-1], probe=[[int(a), int(b), int(c), int(q)] for a, b, c, q in re.findall(r"PRELCG P: probing by the LCG engine: (\d+) of (\d+) binaries probed .*?, (\d+) fixed, (\d+) bounds tightened", t)], ptick=sum(float(x) for x in re.findall(r"PRELCG P: probing by.*ticks ([\d.e+]+)\)", t)), kept=[int(x) for x in re.findall(r"VIWHY k: (\d+) of", t)])
    if f.exists():
        nf = nb = ni = 0; w = 0
        for l in open(f):
            q = l.split()
            if q[0] == "H": d["H"] = q[1:6]
            elif q[0] == "C":
                if q[6] == "1" and float(q[4]) < float(q[5]): nf += 1; nb += q[7] == "1" and float(q[4]) == 0 and float(q[5]) == 1; ni += q[7] == "1"
        d.update(free=nf, bin=nb, ints=ni); f.unlink()
    g.unlink(missing_ok=True); open(Path(__file__).with_name("viwhy_pre.jsonl"), "a").write(json.dumps(d) + "\n")
