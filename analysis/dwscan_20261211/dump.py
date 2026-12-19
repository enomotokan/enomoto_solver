"""DWSCAN の 1 段目: 240 問の ENOMOTO の前処理の後の問題を書き出す (診断 ENOMOTO_MIP_DEBUG_PRESOLVED_MPS、解き方は変えない)。

使い方 (リポジトリの根で): python analysis/dwscan_20261211/dump.py [並列数=3]
- 各問題を 1 スレッドの別プロセスで解き始め、前処理の後の問題のファイルができたらそのプロセスを止める。
- 畳み込み (ENOMOTO_MIP_FOLD) は止める (畳むと同一ブロックが 1 つに畳まれ、前処理だけの行列にならないため)。
- 書き出し先は OUT (リポジトリの外、コミットしない)。結果の一覧は dump.jsonl (問題、行・列の数、前処理の秒、状態)。
- 途中から再開できる (dump.jsonl に行がある問題は飛ばす)。
"""
import gzip, json, os, re, shutil, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

WT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
OUT = Path(os.environ.get("DWSCAN_PRE", "/home/user/dwscan_pre"))
PROBS = json.load(open(WT / "analysis/rel240c_20261204/problems.json"))["all"]
TL = 600  # 求解の上限 (前処理がこれより長い問題は書き出せない)
RES = HERE / "dump.jsonl"


def one(p):
    OUT.mkdir(parents=True, exist_ok=True)
    f = OUT / f"{p}.mps"
    if f.exists():
        f.unlink()
    env = dict(os.environ, ENOMOTO_MIP_FOLD="0", ENOMOTO_MIP_DEBUG_PRESOLVED_MPS=str(f))
    log = OUT / f"{p}.log"
    t0 = time.time()
    with open(log, "w") as lf:
        pr = subprocess.Popen([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours",
                               str(WT / ".miplib_cache" / f"{p}.mps"), "--time-limit", str(TL), "--threads", "1"],
                              stdout=lf, stderr=subprocess.STDOUT, env=env)
        st = "timeout"
        while time.time() - t0 < TL + 60:
            if f.exists():
                st = "ok"
                break
            if pr.poll() is not None:
                st = "exited"  # 書き出す前に終わった (前処理で解けた・実行不能など)
                break
            time.sleep(0.2)
        if pr.poll() is None:
            pr.kill()
            pr.wait()
    wall = time.time() - t0
    txt = log.read_text(errors="replace")
    m = re.search(r"DEBUG_PRESOLVED_MPS: wrote .* \((\d+) rows, (\d+) columns, after presolve \(([^)]*)\)", txt)
    rec = {"problem": p, "status": st, "wall": round(wall, 2)}
    if m:
        rec.update(rows=int(m.group(1)), cols=int(m.group(2)), stage=m.group(3))
    if st == "ok":
        with open(f, "rb") as a, gzip.open(str(f) + ".gz", "wb", compresslevel=3) as b:
            shutil.copyfileobj(a, b)
        f.unlink()
    else:
        rec["tail"] = txt[-400:]
    if st == "ok":
        log.unlink()
    return rec


if __name__ == "__main__":
    par = int(sys.argv[1]) if len(sys.argv) > 1 else 3
    done = set()
    if RES.exists():
        done = {json.loads(l)["problem"] for l in open(RES)}
    todo = [p for p in PROBS if p not in done]
    with ThreadPoolExecutor(par) as ex, open(RES, "a") as out:
        for rec in ex.map(one, todo):
            out.write(json.dumps(rec, ensure_ascii=False) + "\n")
            out.flush()
            print(rec["problem"], rec["status"], rec.get("rows"), rec.get("cols"), rec["wall"], flush=True)
