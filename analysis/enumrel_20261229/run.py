"""enumrel の回し手: python3 run.py 出力の置き場 文字 (ENOMOTO_MIP_ENUMREL) 並べる数 時間の上限 問題... [NAME=値 ...]
1 問ずつ別のプロセスで 1T・種 1 で回し、標準エラーの ENUMREL: の行と結果を 置き場/<問題>.txt に残す (あるものは飛ばす)。
問題は hard (18 問)・all (256 問)・p58・heavy (列挙が重い 6 問) でも指定できる。秒を読むときは並べる数を 1 にすること。"""
import json, os, subprocess, sys, time, concurrent.futures as cf
from pathlib import Path
D = Path(__file__).resolve().parent; WT = D.parents[1]
out, let, par, tl, *rest = sys.argv[1:]; O = D / out; O.mkdir(exist_ok=True)
P = json.loads((D.parent / "rltcount_20261228/problems.json").read_text())
if (D / "sets.json").exists(): P.update(json.loads((D / "sets.json").read_text()))
P["heavy"] = ["ex9", "ex10", "physiciansched3-4", "neos-2746589-doon", "irish-electricity", "ns1760995"]
env = dict(os.environ, PYTHONPATH=str(WT / "python"), OPENBLAS_NUM_THREADS="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_LOG="1")
if let != "-": env["ENOMOTO_MIP_ENUMREL"] = let
env.update(a.split("=", 1) for a in rest if "=" in a)
names = list(dict.fromkeys(n for a in rest if "=" not in a for n in P.get(a, [a])))
KEEP = ("ENUMREL:", "MIP: ENUM:", "MIP: PRBENUM", "MIP: PRBEXT", "MIP: presolved")
def one(n):
    f = O / f"{n}.txt"
    if f.exists(): return
    t = time.time(); L = []
    with subprocess.Popen([sys.executable, str(D.parent / "rel240g_20261228/worker.py"), "ours", str(WT / ".miplib_cache" / f"{n}.mps"), tl, "1", "1e-4"], cwd="/", env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace") as p:
        for s in p.stdout:
            if s.startswith(KEEP) or s.startswith("{") or "panicked" in s: L.append(s[:4000])
        rc = p.wait()
    tmp = f.with_suffix(".part"); tmp.write_text("".join(L) + f"END rc {rc} secs {time.time() - t:.1f}\n"); tmp.rename(f); print(n, rc, round(time.time() - t, 1), flush=True)
with cf.ThreadPoolExecutor(int(par)) as ex: list(ex.map(one, names))
print("済み")
