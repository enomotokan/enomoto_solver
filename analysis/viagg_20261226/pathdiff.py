"""札の入・切で道筋が変わる問題を数える: python3 pathdiff.py python の置き場 出力.jsonl 並列 秒 札=値 (240 問 + P58、続きから回る。1T・種 1)
根のカットのループの後まで (診断 VIAGG=stop) のログから、秒と時刻と札の出力を消して切・入を比べる。違ったら切をもう 1 度回し、切どうしが違えば noise とする"""
import json, os, re, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
py, out, par, lim, flag = sys.argv[1], Path(sys.argv[2]), int(sys.argv[3]), sys.argv[4], sys.argv[5].split("=", 1); sys.argv[1:] = ["1"]
R = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(R / "scripts"), str(R / "analysis/gapnow_20261223/vbcount")]
import run_miplib_benchmark as rb
import vbcount as V
def root(p, on):
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=py, ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_THREADS="1", ENOMOTO_MIP_DIAG_VIAGG="stop")
    if on: env[flag[0]] = flag[1]
    try:
        q = subprocess.run([sys.executable, str(R / "analysis/viagg_20261226/one.py"), str(rb.fetch(p, R / ".miplib_cache")), lim], env=env, cwd=R, capture_output=True, text=True, errors="replace", timeout=int(lim) + 300)
        log = q.stdout + q.stderr
    except subprocess.TimeoutExpired: return None, None
    end = log.count("VIAGG {") > 1 or "\nDONE" in log
    # 前処理の結果 (行・列の数) とカットの周の行 (周・本数・目的値) だけを、秒を消して比べる
    L = [re.sub(r"\(?[\d.]+ ?s\)?", "", l) for l in log.split("\n") if re.match(r"MIP: cut round|MIP: new incumbent|Presolve:|DONE|Result:", l)]
    return end, L
def one(p):
    if p in done: return
    t = time.time()
    try:
        (e0, a), (e1, b) = root(p, 0), root(p, 1)
        r = {"p": p, "end": [e0, e1], "same": a == b, "n": a and len(a)}
        if a is not None and b is not None and a != b:
            n = min(len(a), len(b)); i = next((i for i in range(n) if a[i] != b[i]), n)
            r.update(prefix=i == n, off=a[i:i + 1], on=b[i:i + 1], noise=root(p, 0)[1] != a)
    except Exception as e: r = {"p": p, "err": repr(e)[:200]}
    r["wall"] = round(time.time() - t, 1)
    with open(out, "a") as f: f.write(json.dumps(r, ensure_ascii=False) + "\n")
done = {json.loads(l)["p"] for l in open(out)} if out.exists() else set()
with ThreadPoolExecutor(par) as ex: list(ex.map(one, sorted(V.m240 | V.p58)))
