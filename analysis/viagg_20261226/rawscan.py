"""試作 IMPLBD_RAW がどの問題の根で働くか: python3 rawscan.py python の置き場 出力.jsonl 並列 秒 問題... (続きから回る)
根のカットのループの後まで (診断 VIAGG=stop) を、札の入・切で解き、入で戻したカットの数と根の下界を記録する。札が一度も働かなければ切は回さない。1T・種 1"""
import json, os, re, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
R = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(R / "scripts"))
import run_miplib_benchmark as rb
py, out, par, lim = sys.argv[1], Path(sys.argv[2]), int(sys.argv[3]), sys.argv[4]
done = {json.loads(l)["p"] for l in open(out)} if out.exists() else set()
def root(p, on):
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=py, ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_THREADS="1", ENOMOTO_MIP_DIAG_VIAGG="stop")
    if on:
        env["ENOMOTO_MIP_IMPLBD_RAW"] = "1"
    t = time.time()
    try:
        q = subprocess.run([sys.executable, str(R / "analysis/viagg_20261226/one.py"), str(rb.fetch(p, R / ".miplib_cache")), lim], env=env, cwd=R, capture_output=True, text=True, timeout=int(lim) + 300)
        log = q.stdout + q.stderr
    except subprocess.TimeoutExpired as e:
        log = (e.stderr or b"").decode(errors="replace")
    c = re.findall(r"MIP: cut round (\d+): \d+ cuts .*?obj (\S+) \(([\d.]+)s\)", log)
    return {"back": sum(int(x) for x in re.findall(r"IMPLBD_RAW: (\d+) implied", log)), "rounds": len(c), "obj": float(c[-1][1]) if c else None, "t": float(c[-1][2]) if c else None, "end": log.count("VIAGG {") > 1, "wall": round(time.time() - t, 1)}
def one(p):
    try:
        r = {"p": p, "on": root(p, True)}
        if r["on"]["back"]:
            r["off"] = root(p, False)
    except Exception as e:
        r = {"p": p, "err": repr(e)[:200]}
    with open(out, "a") as f:
        f.write(json.dumps(r, ensure_ascii=False) + "\n")
with ThreadPoolExecutor(par) as ex:
    list(ex.map(one, [p for p in dict.fromkeys(sys.argv[5:]) if p not in done]))
