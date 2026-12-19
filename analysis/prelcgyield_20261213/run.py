"""前処理の LCG (PRELCG) が出す大域的な情報を 240 問で数える (HEAD5 の依頼・利用者の指示、2026-12-13)。
- 問題: analysis/rel240d_20261209/problems.json の all (MIPLIB 2017 benchmark 240 問)。
- 回し方: 今の先端の既定、1T・種 1・上限 600 秒 (前の 240 問の比べと同じ秒。前処理の時間の割り当てもこの秒で決まる)。
  `ENOMOTO_MIP_PHASE_INC` の `presolve_end` が出た 0.2 秒後に打ち切る (根に入らない)。打ち切れずに 660 秒を越えたら `wall` の印。
- 拾う行 (標準エラー、読んだ時刻を求解の始めからの秒で添える): `MIP: PRELCG`・`MIP: clique extension`・`MIP: probing`・
  `MIP-PHASE`・`MIP-INC`・`PRETIME`。集計は summ.py。
- 結果は res.jsonl に 1 問 1 行で足す (途中から再開できる。済んだ問題は飛ばす)。
使い方 (リポジトリの根から、測定用にビルドした版の python で): OPENBLAS_NUM_THREADS=1 timeout 6900 python analysis/prelcgyield_20261213/run.py"""
import json, os, subprocess, sys, threading, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
TL, KILL = 600, "presolve_end"
PROBS = json.loads((WT / "analysis/rel240d_20261209/problems.json").read_text())["all"]
OUT = D / "res.jsonl"
# 試し: PY_PROBS=問題,問題 で絞り、res_try.jsonl に書く
if os.environ.get("PY_PROBS"):
    PROBS, OUT = os.environ["PY_PROBS"].split(","), D / "res_try.jsonl"
COMMIT = subprocess.run(["git", "-C", str(WT), "rev-parse", "--short=9", "HEAD"], capture_output=True, text=True).stdout.strip()
KEEP = ("MIP: PRELCG", "MIP: clique extension", "MIP: probing", "MIP-PHASE", "MIP-INC", "PRETIME", "MIP: presolve: rows")
done = set()
if OUT.exists():
    for l in OUT.read_text().splitlines():
        if l.strip():
            r = json.loads(l)
            if r.get("killed") != "crash":
                done.add(r["problem"])


def run_one(mps):
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update({"ENOMOTO_MIP_LOG": "1", "ENOMOTO_MIP_PHASE_INC": "1", "ENOMOTO_MIP_THREADS": "1", "ENOMOTO_T_MIP_SEED": "1", "OPENBLAS_NUM_THREADS": "1"})
    t0 = time.time()
    pr = subprocess.Popen([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(TL), "--threads", "1"],
                          cwd=WT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
    lines, ev = [], threading.Event()
    def rd():
        for l in pr.stderr:
            if l.startswith(KEEP):
                if len(lines) < 4000:
                    lines.append([round(time.time() - t0, 3), l.rstrip()[:1500]])
                if l.startswith("MIP-PHASE " + KILL):
                    ev.set()
    th = threading.Thread(target=rd, daemon=True); th.start()
    killed = None
    while pr.poll() is None:
        if ev.wait(0.2):
            time.sleep(0.2); pr.kill(); killed = KILL; break
        if time.time() - t0 > TL + 60:
            pr.kill(); killed = "wall"; break
    pr.wait(); th.join(5)
    if killed is None:
        killed = "exit" if pr.returncode == 0 else "crash"
    return {"killed": killed, "returncode": pr.returncode, "wall": round(time.time() - t0, 2), "lines": lines}


for p in PROBS:
    if p in done:
        continue
    try:
        mps = rb.fetch(p, WT / ".miplib_cache")
    except Exception as e:  # noqa: BLE001
        with open(OUT, "a") as f:
            f.write(json.dumps({"problem": p, "killed": "fetch_error", "error": str(e)[:200]}) + "\n")
        continue
    r = run_one(mps)
    r.update({"problem": p, "tl": TL, "commit": COMMIT})
    with open(OUT, "a") as f:
        f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(p, r["killed"], r["wall"], sum(1 for _, l in r["lines"] if l.startswith("MIP: PRELCG round")), flush=True)
