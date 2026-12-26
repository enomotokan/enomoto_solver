"""含意のまとめ上げの数え (診断 ENOMOTO_MIP_DIAG_VIAGG)。
使い方: python3 count.py 出力.jsonl 形 (start / end) 並列の数 秒の上限 問題... (問題の代わりに @bench @p58 @coll で sets.json の組)
start = 前処理の後・カットの前だけ、end = 根のカットのループの前と後。続きから回る (出力にある問題は飛ばす)。1T・種 1。
秒は並列で回すので比べない。"""
import json, os, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
R = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(R / "scripts"))
import run_miplib_benchmark as rb
out, form, par, lim = Path(sys.argv[1]), sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
sets = json.load(open(R / "analysis/pairrow_20261225/sets.json"))
probs = []
for a in sys.argv[5:]:
    probs += sets[a[1:]] if a[0] == "@" else [a]
done = {json.loads(l)["p"] for l in open(out)} if out.exists() else set()
probs = [p for p in dict.fromkeys(probs) if p not in done]
def one(p):
    r = {"p": p, "form": form}
    t = time.time()
    try:
        mps = rb.fetch(p, R / ".miplib_cache")
        env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
        env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=str(R / "python"), ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_THREADS="1", ENOMOTO_MIP_DIAG_VIAGG="start" if form == "start" else "stop")
        q = subprocess.run([sys.executable, str(R / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(lim), "--threads", "1"], env=env, cwd=R, capture_output=True, text=True, timeout=lim + 600)
        log = q.stdout + q.stderr
        r["rc"] = q.returncode
        r["v"] = [json.loads(l[6:]) for l in log.splitlines() if l.startswith("VIAGG {")]
        r["clqext"] = [l for l in log.splitlines() if "clique row" in l.lower() and "ext" in l.lower()][:2]
        if not r["v"]:
            r["tail"] = log[-300:]
    except subprocess.TimeoutExpired:
        r["rc"] = "timeout"
    except Exception as e:
        r["rc"] = repr(e)[:200]
    r["wall"] = round(time.time() - t, 1)
    with open(out, "a") as f:
        f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(p, r["rc"], len(r.get("v", [])), r["wall"], flush=True)
with ThreadPoolExecutor(par) as ex:
    list(ex.map(one, probs))
