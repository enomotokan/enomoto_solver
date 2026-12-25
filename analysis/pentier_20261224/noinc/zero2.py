"""目的 0 の求解の続きの診断 (HEAD5 の 3 点): python3 zero2.py 分 腕 種 [問題...] → zero2.jsonl (続きから)。版は es_pen (既定のまま)。環境変数 TH = スレッド (既定 1。1 なら 3 本並列、4 なら 1 本ずつ)、TL = 秒 (既定 300)。
腕: def = 今の形。
sub0 = 本体の前処理の後の問題 (ENOMOTO_MIP_DEBUG_DUMP_PRESOLVED3) の目的を 0 にして解く。src から消えた試作 ENOMOTO_MIP_ZEROOBJ (根の問題を写したサブ MIP、1000 ノード・20 秒まで) の代わり。
  違い: 根で締まった境界は入らない、サブ MIP 用の軽い設定でなく普通の求解。value = 前処理後の問題の目的で測った値。
start = 目的 0 の解 (mk で作る。整数列を固定して元の目的で解き直したもの) を ENOMOTO_MIP_START_FILE で渡した今の形。acc = 受け取りのログ。
mk = 目的 0 で解き (TH に関わらず 1T)、解を gapnow_vb/raise/start/<問題>_s<種>.txt に書く。t0 = その秒。
mkpre = 前処理後の問題をそのまま残し、sub0 と同じく解いた解を gapnow_vb/raise/start/<問題>_s<種>_pre.{mps,txt} に書く。
prestart / predef = その前処理後の問題 (目的は元のまま) を、解を渡して / 渡さずに解く。start は双対の縮約で解が落ちて捨てられることが多いため (13 節)。
inc = [起動からの実時間, 目的値, 出どころ] (成分に分けた問題では小さい成分の解も混ざる)。"""
import atexit, json, os, re, subprocess, sys, threading, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
A = sys.argv[1:]; sys.argv[1:] = ["1", "1"]
import importlib; R = importlib.import_module("raise")
import numpy as np, highspy
V = R.V; D = R.D; O = D / "zero2.jsonl"; S = R.TMP / "start"; S.mkdir(exist_ok=True)
MIN, ARM, SEED, PS = float(A[0]), A[1], A[2], A[3:]; TL = int(os.environ.get("TL", "300")); TH = os.environ.get("TH", "1")
W = R.W.replace("None, None, 1)", "None, None, int(sys.argv[3]))")
def run(f, th, **kv):
    env = {k: v for k, v in V.env0.items() if not k.startswith("ENOMOTO_")}; env.update(PYTHONPATH=str(R.WT / "python"), ENOMOTO_T_MIP_SEED=SEED, ENOMOTO_MIP_LOG="1", **kv)
    t0 = time.time(); q = subprocess.Popen([sys.executable, "-c", W, str(f), str(TL), th], env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, errors="replace", cwd="/")
    out = []; t = threading.Thread(target=lambda: out.append(q.stdout.read())); t.start(); inc = []; acc = []
    for l in q.stderr:
        m = re.match(r"MIP: new incumbent (\S+) at node (\d+) .*\[(.*)\]", l)
        if m: inc.append([round(time.time() - t0, 2), float(m[1]), m[3]])
        if "START_FILE" in l or "start solution" in l: acc.append(l.strip()[:200])
    q.wait(); t.join(); r = next((json.loads(l) for l in reversed(out[0].splitlines()) if l.startswith("{")), {"status": "crash", "x": None})
    return dict(rc=q.returncode, **r), inc, acc
def job(p):
    key = (p, SEED, ARM, TH, TL)
    if key in done or time.time() - V.T0 > MIN * 60: return
    m, _ = V.fetch(p); e = {}
    if ARM == "mk":
        f, tmp = R.build(p, "obj0"); r, inc, acc = run(f, "1", ENOMOTO_MIP_PENTIER="0"); tmp.unlink(); x = r.pop("x")
        if x:
            h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("time_limit", 120.0); h.readModel(str(m)); n = h.getNumCol(); g = {}; R.cover.get(p, g)
            I = np.array([k != highspy.HighsVarType.kContinuous for k in h.getLp().integrality_]); j = np.flatnonzero(I & ~g["q"]).astype(np.int32); v = np.round(np.array(x)[j]); h.changeColsBounds(len(j), j, v, v); h.run()
            y = np.array(h.getSolution().col_value); y[I] = np.round(y[I]); (S / f"{p}_s{SEED}.txt").write_text("\n".join(map(repr, y.tolist())) + "\n"); e["value"] = h.getInfo().objective_function_value; e["st"] = str(h.getModelStatus())
    elif ARM in ("prestart", "predef"):
        b = S / f"{p}_s{SEED}_pre"
        r, inc, acc = run(f"{b}.mps", TH, **({"ENOMOTO_MIP_START_FILE": f"{b}.txt"} if ARM == "prestart" else {})); r.pop("x")
    elif ARM in ("sub0", "mkpre"):
        f = R.TMP / f"{p}_{SEED}_pre.mps"; env = {k: v for k, v in V.env0.items() if not k.startswith("ENOMOTO_")}
        env.update(PYTHONPATH=str(R.WT / "python"), ENOMOTO_T_MIP_SEED=SEED, ENOMOTO_MIP_DEBUG_DUMP_PRESOLVED3=str(f), ENOMOTO_MIP_DEBUG_STOP_PRESOLVED="1")
        t0 = time.time(); subprocess.run([sys.executable, "-c", W, str(m), str(TL), TH], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, cwd="/"); e["pre"] = round(time.time() - t0, 1)
        h = highspy.Highs(); h.setOptionValue("output_flag", False); h.readModel(str(f)); n = h.getNumCol(); c = np.array(h.getLp().col_cost_); off = h.getLp().offset_
        if ARM == "mkpre": (S / f"{p}_s{SEED}_pre.mps").write_bytes(f.read_bytes())
        h.changeColsCost(n, np.arange(n, dtype=np.int32), np.zeros(n)); h.writeModel(str(f)); e["size"] = [h.getNumRow(), int((np.array(h.getLp().col_lower_) < np.array(h.getLp().col_upper_)).sum())]
        r, inc, acc = run(f, TH, ENOMOTO_MIP_PENTIER="0"); f.unlink(); x = r.pop("x"); e["value"] = float(c @ np.array(x)[:n] + off) if x else None
        if ARM == "mkpre" and x: (S / f"{p}_s{SEED}_pre.txt").write_text("\n".join(map(repr, x[:n])) + "\n")
    else:
        r, inc, acc = run(m, TH, **({"ENOMOTO_MIP_START_FILE": str(S / f"{p}_s{SEED}.txt")} if ARM == "start" else {})); r.pop("x")
    r = dict(problem=p, seed=SEED, arm=ARM, th=TH, tl=TL, **r, **e, acc=acc, inc=inc)
    with V.LOCK: open(O, "a").write(json.dumps(r) + "\n"); print(time.strftime("%H:%M:%S"), *[v for k, v in r.items() if k != "inc"], inc[:1], inc[-1:], flush=True)
if __name__ == "__main__":
    if V.MARK.exists(): sys.exit("ほかの計測中")
    V.MARK.write_text(f"pid {os.getpid()}\nwhat gapnow zero2\n"); atexit.register(lambda: V.MARK.unlink(missing_ok=True))
    done = {(r["problem"], r["seed"], r["arm"], r["th"], r["tl"]) for r in map(json.loads, open(O))} if O.exists() else set()
    with ThreadPoolExecutor(3 if TH == "1" else 1) as ex: list(ex.map(job, PS))
