"""試作 IMPLBD_RAW の解く時間の計測: python3 rawtime.py python の置き場 出力.jsonl 秒 スレッド(1,4) 種(1,2,3) 問題... (続きから回る。並列にしない)
札は環境変数 RAWTIME_FLAG=名前=値 で替えられる (既定は ENOMOTO_MIP_IMPLBD_RAW=1)。back は、その札が働いた数 (札のログの行から)。
同じ (問題, 種, スレッド) の切・入を続けて回し、組ごとに順を入れ替える (先に回す側の有利を消す)。ログ全体は 出力の置き場/log に残す"""
import json, os, re, subprocess, sys, time
from pathlib import Path
R = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(R / "scripts"))
import run_miplib_benchmark as rb
FLAG = os.environ.get("RAWTIME_FLAG", "ENOMOTO_MIP_IMPLBD_RAW=1").split("=", 1)
HIT = {"ENOMOTO_MIP_IMPLBD_RAW": r"IMPLBD_RAW: (\d+) implied", "ENOMOTO_MIP_CLQUNIT": r"CLQUNIT a: scaled (\d+)"}[FLAG[0]]
py, out, lim = sys.argv[1], Path(sys.argv[2]), sys.argv[3]
done = {(d["p"], d["seed"], d["t"], d["arm"]) for d in map(json.loads, open(out))} if out.exists() else set()
logd = out.parent / "log"; logd.mkdir(exist_ok=True)
k = int(sys.argv[4][0]) + int(sys.argv[5][0])  # 呼び出しごとに先に回す腕を変える
for th in sys.argv[4].split(","):
    for sd in sys.argv[5].split(","):
        for p in sys.argv[6:]:
            k += 1
            for arm in (["off", "on"] if k % 2 else ["on", "off"]):
                if (p, sd, th, arm) in done:
                    continue
                env = {a: b for a, b in os.environ.items() if not a.startswith("ENOMOTO_")}
                env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=py, ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED=sd, ENOMOTO_MIP_THREADS=th)
                if arm == "on":
                    env[FLAG[0]] = FLAG[1]
                t = time.time()
                try:
                    q = subprocess.run([sys.executable, str(R / "analysis/viagg_20261226/solve1.py"), str(rb.fetch(p, R / ".miplib_cache")), lim, th], env=env, cwd=R, capture_output=True, text=True, timeout=int(lim) * 2 + 300)
                    log = q.stdout + q.stderr
                except subprocess.TimeoutExpired as e:
                    log = (e.stdout or b"").decode(errors="replace") + (e.stderr or b"").decode(errors="replace") + "\nTIMEOUT"
                (logd / f"{p}_{sd}_{th}_{arm}.txt").write_text(log)
                res = re.findall(r"^RESULT (.*)$", log, re.M)
                d = {"p": p, "seed": sd, "t": th, "arm": arm, "wall": round(time.time() - t, 2), **(json.loads(res[-1]) if res else {"st": None}),
                     "back": sum(int(x) for x in re.findall(HIT, log)), "singular": len(re.findall(r"BASIS_BACK: singular", log)),
                     "lpfail": len(re.findall(r"root LP failed|DEBUG_EXT_BAILOUT", log)), "end": log.strip().split("\n")[-1][:80]}
                with open(out, "a") as f:
                    f.write(json.dumps(d, ensure_ascii=False) + "\n")
