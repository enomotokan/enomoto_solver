"""2 節の数え: python3 try.py 出力.jsonl 並べる数 腕 (row|cut) 問題... (名前の代わりに sets.json の pilot・known・rest も可)
1 問ずつ (a) → 試しのくり返し → (c) を回し、1 行の JSON を足す (あるものは飛ばす)。ログは log/<腕>/<問題>/。
(c) は B が L より上がった問題だけ。300 秒の既定は同じ .jsonl に c300 として足す。"""
import json, math, os, re, subprocess, sys, time, concurrent.futures as cf, threading
from fractions import Fraction as F
from pathlib import Path
D = Path(__file__).resolve().parent; WT = D.parents[1]; sys.path[:0] = [str(D), str(D.parent / "binpackcut_20261229")]
from run_opt import opt; from objrow import objrow
CAP = 300.0; GAP = 1e-4
LCGOFF = dict(ENOMOTO_MIP_PRELCG="0", ENOMOTO_MIP_ROOTLCG="0", ENOMOTO_MIP_LCGBANK="0", ENOMOTO_MIP_LCGTHREAD="0")
PKG = Path(os.environ.get("BT_PKG", str(WT / "python")))   # 測る版の置き場 (取り込みで変わらないよう写しを使う)
BASE = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")} | dict(PYTHONPATH=str(PKG), OPENBLAS_NUM_THREADS="1", ENOMOTO_T_MIP_SEED=os.environ.get("BT_SEED", "1"), ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_REORDER="0")
STEPS = json.loads((D / "steps.json").read_text())   # steps.py
lock = threading.Lock(); stop = threading.Event()
def solve(n, log, tl, env, U="-", row="-"):
    p = subprocess.run([sys.executable, str(D / "worker.py"), str(WT / ".miplib_cache" / f"{n}.mps"), repr(tl), U, row], cwd="/", env=BASE | env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, errors="replace", timeout=tl * 3 + 1200)
    log.parent.mkdir(parents=True, exist_ok=True); keep = [s[:400] for s in p.stderr.splitlines() if re.match(r"FORMSTAGE|MIP: (root LP|solving the root LP|presolve|closed|the .* closed|ROOTLCG|LCG)|MIP: cut round \d+0?:|thread|BOUNDTRY", s) or "panicked" in s]
    log.write_text("\n".join(keep[:60] + ["..."] + keep[-60:] if len(keep) > 120 else keep) + "\n" + p.stdout + f"rc {p.returncode}\n")
    try: r = json.loads(p.stdout.splitlines()[-1])
    except Exception: r = dict(status=f"crash rc {p.returncode}", bound=None, objective=None, time=0.0)
    return r, p.stderr
def one(n, arm):
    t00 = time.time(); G = D / "log" / Path(sys.argv[1]).stem / arm / n; mx = objrow(WT / ".miplib_cache" / f"{n}.mps")
    sg = -1 if mx[2] else 1; s = F(STEPS[n][0] or 0); o = opt(n)   # 以下、下界・U は最小化の形
    a, e = solve(n, G / "a.txt", CAP, dict(ENOMOTO_MIP_FORMSTAGE="x"))
    r = dict(problem=n, arm=arm, step=float(s), opt=o, a_status=a["status"], t0=a["time"], tries=[])
    L = None if a["bound"] is None else sg * a["bound"]; r["L"] = L
    if a["status"] in ("optimal", "infeasible") or L is None or a["time"] >= CAP - 1:
        r["end"] = "根で終わり" if a["status"] in ("optimal", "infeasible") else "根のカットの終わりに着かない"; return r
    m = re.search(r"MIP: root LP (-?[\d.e+-]+) \(", e); lp = float(m[1]) if m else L; r["rootlp"] = lp   # ログは最小化の形
    lat = s > 0 and float(s) >= GAP * abs(L); tol = GAP * abs(L); mn = float(s) if lat else tol or float(min(map(abs, mx[0].values())))
    w = mn if lat else max(L - lp, mn); r["lat"] = lat; B = L; T = tot = a["time"]; fail = hard = math.inf; k = 0; b = a["time"]
    up = lambda x: math.ceil(F(x) / s - F(1, 10**6))   # 格子の番号 (下界の丸めの余裕 1e-6 刻み)
    while tot < CAP:
        if lat: q = up(B) + max(round(w / float(s)), 1) - 1; U = float(q * s); cut = float((q + F(1, 2)) * s); nb = float((q + 1) * s)
        else: U = cut = B + w; nb = float(up(U) * s) if s > 0 else U
        if U >= fail:
            if w > mn * (1 + 1e-9): w = max(w / 2, mn); continue
            if hard <= U: break   # 目的 <= U の解がある
            fail = hard; b *= 2; continue   # 予算を倍にして、外れた U をもう一度
        k += 1; x, e = solve(n, G / f"{k}.txt", CAP - tot, LCGOFF | dict(ENOMOTO_MIP_FORMSTAGE="xSL", ENOMOTO_T_MIP_BOUNDTRY_SECS=repr(b), ENOMOTO_MIP_CUTOFF=repr(sg * cut)), repr(sg * U), arm)
        tot += x["time"]; ok = x["status"] == "infeasible"; q1 = re.search(r"FORMSTAGE L: root loop end lb (\S+) incumbent (.*) secs ([\d.]+)", e); q2 = re.search(r"lcg closed (\w+) incumbent (.*) conflicts (\d+) lcg secs ([\d.]+)", e)
        m = re.search(r"MIP: root LP (-?[\d.e+-]+) \(", e); st = ("L" if q1 else "S" if "FORMSTAGE S:" in e else "C" if m else "R" if "solving the root LP" in e else "P") if ok else ""
        q3 = re.search(r"FORMSTAGE S: simple loop (.*) rounds (\d+) .* secs ([\d.]+)", e)
        r["tries"].append(dict(b=round(b, 2), sl=q3 and [q3[1], int(q3[2]), float(q3[3])], U=U, nb=nb, ok=ok, stage=st, status=x["status"], secs=x["time"], rootlp=float(m[1]) if m else None, cutlb=float(q1[1]) if q1 else None, pre=float(q1[3]) if q1 else None, conf=int(q2[3]) if q2 else None, lcg=float(q2[4]) if q2 else None, sol=bool(x["objective"] is not None)))
        if ok:
            if nb - (o if o is not None else math.inf) > 1e-6 * max(1, abs(o or 0)): r["WRONG"] = [nb, o]; stop.set(); B = nb; break
            B = nb; T = tot; w = w * 2 if fail == math.inf else max((fail - B) / 2, mn)
        else:
            if x["objective"] is not None: hard = fail = min(hard, fail, U)
            if w <= mn * (1 + 1e-9):
                if x["objective"] is not None or x["status"].startswith("crash"): break
                b *= 2   # 最小の幅で外れた: 予算を倍にしてもう一度
            else: fail = min(fail, U); w = max(w / 2, mn)
    r.update(B=B, T=T, tot=tot, end="済み")
    if B > L and "WRONG" not in r:
        c, _ = solve(n, G / "c.txt", T, {}); r["c"] = None if c["bound"] is None else sg * c["bound"]; r["c_status"] = c["status"]; r["c_time"] = c["time"]
        if arm == "row": c, _ = solve(n, G / "c300.txt", CAP, {}); r["c300"] = None if c["bound"] is None else sg * c["bound"]; r["c300_status"] = c["status"]
        r["win"] = r["c"] is not None and B - r["c"] > max(GAP * max(abs(B), abs(r["c"])), 1e-6); r["close"] = None if o is None or r["c"] is None or o <= r["c"] else (B - r["c"]) / (o - r["c"])
    r["wall"] = round(time.time() - t00, 1); return r
T0 = time.time()
def job(n):
    if stop.is_set() or time.time() - T0 > 60 * float(os.environ.get('BT_MIN', '95')): return   # 裏の上限 2 時間の前に、新しい問題を始めるのをやめる
    try: r = one(n, arm)
    except Exception as e: r = dict(problem=n, arm=arm, end=f"台本の誤り {type(e).__name__} {str(e)[:200]}")
    with lock: open(out, "a").write(json.dumps(r, ensure_ascii=False) + "\n"); print(time.strftime("%H:%M"), n, r.get("end"), "L", r.get("L"), "B", r.get("B"), "c", r.get("c"), "win", r.get("win"), "".join(t["stage"] or "x" for t in r.get("tries", [])), "**誤り**" if "WRONG" in r else "", flush=True)
if __name__ == "__main__":
    out, par, arm = D / sys.argv[1], int(sys.argv[2]), sys.argv[3]; S = json.loads((D / "sets.json").read_text())
    done = {(j["problem"], j["arm"]) for j in map(json.loads, open(out))} if out.exists() else set()
    M = WT / ".git/measuring"; M.write_text(f"pid {os.getpid()}\nwhat boundtry\n")
    so = next((PKG / "enomoto_solver").glob("_core*.so")).read_bytes(); assert b"FORMSTAGE L: root loop end" in so, "診断の入った版でない"
    import hashlib; print("版", hashlib.sha256(so).hexdigest()[:16], PKG, flush=True)
    try:
        with cf.ThreadPoolExecutor(par) as ex: list(ex.map(job, [n for a in sys.argv[4:] for n in S.get(a, [a]) if (n, arm) not in done]))
    finally: M.unlink(missing_ok=True)
    print("**誤りで止めた**" if stop.is_set() else "済み")
