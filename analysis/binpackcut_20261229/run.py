"""binpackcut の回し手: python3 run.py 出力の置き場 文字 (ENOMOTO_MIP_PACKCUT_LOG) 並べる数 時間の上限 問題... [NAME=値 ...]
1 問ずつ別のプロセスで 1T・種 1 で回し、標準エラーの PACKCUT: の行と終わり方を 置き場/<問題>.txt に残す (あるものは飛ばす)。文字に z があれば、(s も付ければ「最適値より良い解だけ」の)既知の最適値で目的を抑えた上下限で箱の容量を決める
(量の最大を抑える列の形で要る。試作なら暫定解の値を使う所で、ここでは一番有利な値)。問題は named・all・p58 でも指定できる。
時間 (秒) を読むときは並べる数を 1 にすること。"""
import json, os, subprocess, sys, time, concurrent.futures as cf
from pathlib import Path
D = Path(__file__).resolve().parent; WT = D.parents[1]
out, let, par, tl, *rest = sys.argv[1:]; O = D / out; O.mkdir(exist_ok=True); P = json.loads((D / "problems.json").read_text())
env = dict(os.environ, PYTHONPATH=str(WT / "python"), OPENBLAS_NUM_THREADS="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_REORDER="0")
if let != "-": env["ENOMOTO_MIP_PACKCUT_LOG"] = let
env.update(a.split("=", 1) for a in rest if "=" in a); names = [n for a in rest if "=" not in a for n in P.get(a, [a])]
from run_opt import opt, strict
KEEP = ("PACKCUT:", "MIP: DW", "MIP: root LP ", "MIP: presolved", "MIP: cut loop", "MIP: root cuts", "CUTSTOP")
def one(n):
    f = O / f"{n}.txt"
    if f.exists(): return
    t = time.time(); L = []; o = strict(n) if "s" in let else opt(n); e = dict(env, **({"ENOMOTO_T_MIP_PACKCUT_CUT": repr(o)} if o is not None and "z" in let else {}))
    with subprocess.Popen([sys.executable, str(D.parent / "rel240g_20261228/worker.py"), "ours", str(WT / ".miplib_cache" / f"{n}.mps"), tl, "1", "1e-4"], cwd="/", env=e, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace") as p:
        for s in p.stdout:
            if s.startswith(KEEP) or s.startswith("{") or "panicked" in s: L.append(s[:1500])
        rc = p.wait()
    tmp = f.with_suffix(".part"); tmp.write_text("".join(L) + f"END rc {rc} secs {time.time() - t:.1f}\n"); tmp.rename(f); print(n, rc, round(time.time() - t, 1), flush=True)
with cf.ThreadPoolExecutor(int(par)) as ex: list(ex.map(one, names))
print("済み")
