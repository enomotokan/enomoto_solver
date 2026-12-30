"""診断 ENOMOTO_MIP_DIAG_MIR2 の計測: python3 run.py <出力.jsonl> <並列> <点 a,b> <問題,... か all>
環境変数: MIR2_LIB (診断入りの enomoto_solver のある置き場)、MIR2_INST (MPS の置き場)、MIR2_SOL (dbgsol.py の解の置き場、なければ検査なし)、MIR2_TL (根の時間の上限)、MIR2_SEED (種、既定 1)、MIR2_SECS (測りの時間の上限、既定 60 秒)"""
import json, os, re, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; R = D.parents[2]
OUT, J, PTS, P = Path(sys.argv[1]), int(sys.argv[2]), sys.argv[3].split(","), sys.argv[4]
LIB, INST, SOL, TL = os.environ["MIR2_LIB"], Path(os.environ["MIR2_INST"]), Path(os.environ.get("MIR2_SOL", "/none")), os.environ.get("MIR2_TL", "300")
P = (R / "analysis/lbgap3_20261228/names256.txt").read_text().split() if P == "all" else P.split(",")
done = {(r["p"], r["pt"]) for r in map(json.loads, OUT.open())} if OUT.exists() else set()
def one(a):
    p, pt = a
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(PYTHONPATH=LIB, OPENBLAS_NUM_THREADS="1", ENOMOTO_T_MIP_SEED=os.environ.get("MIR2_SEED", "1"), ENOMOTO_T_MIR2_SECS=os.environ.get("MIR2_SECS", "60"), ENOMOTO_MIP_DIAG_MIR2=pt, ENOMOTO_MIP_GENMEMO="0")
    if (SOL / f"{p}.txt").exists(): env["ENOMOTO_MIP_DEBUG_SOL"] = str(SOL / f"{p}.txt")
    t = time.time(); err = ""
    try:
        q = subprocess.run([sys.executable, str(R / "scripts/enomoto_mip_cli.py"), str(INST / f"{p}.mps.gz"), "--time-limit", TL, "--threads", "1"], capture_output=True, text=True, errors="replace", env=env, timeout=float(TL) * 2 + 120)
        err = q.stderr
    except subprocess.TimeoutExpired: q = None
    m = re.search(r"^MIR2 (\{.*\})$", err, re.M)
    r = dict(p=p, pt=pt, wall=round(time.time() - t, 1), rc=q.returncode if q else "timeout")
    if m: r["r"] = json.loads(re.sub(r"\b(NaN|inf|-inf)\b", "null", m[1]))
    else: r["tail"] = (q.stdout[-300:] if q else "") + err[-300:]
    with OUT.open("a") as o: o.write(json.dumps(r, ensure_ascii=False) + "\n")
with ThreadPoolExecutor(J) as ex: list(ex.map(one, [(p, a) for p in P for a in PTS if (p, a) not in done]))
