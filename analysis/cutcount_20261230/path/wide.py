"""python3 wide.py 置き場 並列 問題の一覧.txt → wide.jsonl。(b) の点を軽い形で書き出し、公平な基準で集計し、大きいファイルは消す (要 PATHCMP_DRV、続きから可)。
基準 base = 当方の全カット (99) + 当方の path の種 3 つ (100・110)。それに 1 種ずつ足した時の下界の伸びを測る: H0 = HiGHS の path (種 1 つ)、H = 同 (種 3 つ)、
Hnov = HiGHS の path で可変上下界は当方のもの、112 = 連続列の可変上下界を HiGHS に合わせた当方、118 = 一般の整数列も合わせた当方、119 = 当方だけで作れる材料の全部、
104 = 重複なら伸ばし続ける、124 = 持ち上げつきの被覆も試す、125 = 119・104・124 の全部 (125x = その種 3 つ)、
126・127 = 118・125 で同点の可変上下界の選びを HiGHS に合わせたもの (127x = 種 3 つ)。
128・129・130 = 100・124・127 で行の余りの無限の側の境界を活動量の範囲で埋めたもの (130x = 種 3 つ)。
131・132 = 127 の表から支配されるものを除き、131 は LP の点によらない並べだけ、132 は被約費用の比べも使うもの。
検査は 20 秒で出た解で、全部の腕のカットを見る。"""
import json, os, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import numpy as np
D = Path(__file__).resolve().parent
def ana(d, st):
    from analyze import bound, highspy, model, parse_cut, read_lp
    T0 = time.time(); f = Path(d) / st; rd = read_lp(f.with_suffix(".lp")); p = Path(d).name.rsplit("_", 1)[0]
    big = f.with_suffix(".ours").stat().st_size > 5e8; S = {}; info = []
    for e in (".highs", ".ours"):
        g = f.with_suffix(e)
        for l in open(g) if g.exists() else []:
            if l[0] in "SI": info.append(l.strip())
            if l[0] != "K": continue
            q = l.split(None, 3)
            if big and q[2] != "0" and q[1] not in ("1", "100", "110"): continue
            k = parse_cut(l.split()); S.setdefault((k[0], k[1]), []).append((k[5], k[6], k[7]))
    r = dict(p=p, pt="b", stem=st, n=rd["n"], m=rd["m"], obj=rd["obj"], off=rd["off"], sg=rd["sg"], cont=sum(t == 0 for t in rd["t"]), big=big, info=info, nohighs=not any(k[0] == 1 for k in S) and not f.with_suffix(".highs").exists())
    h = model(rd); h.setOptionValue("time_limit", 600.0); h.run()
    if h.getModelStatus() != highspy.HighsModelStatus.kOptimal: return dict(r, err="LP が 600 秒で解けない")
    z0 = r["z0"] = h.getInfo().objective_function_value; bs = h.getBasis()
    g = model(rd, rd["m"], True); g.setOptionValue("time_limit", 20.0); g.run(); i = g.getInfo(); sol = np.array(g.getSolution().col_value) if i.primal_solution_status == 2 else None
    r["mip"] = i.objective_function_value if sol is not None else None; bad = {}; n = 0
    for (a, s), ks in S.items():
        for c in ks if sol is not None else []:
            n += 1
            if c[1] @ sol[c[0]] > c[2] + 1e-6 * max(1, abs(c[2]), np.max(np.abs(c[1]))): bad[f"{a}"] = bad.get(f"{a}", 0) + 1
    al = lambda a: [c for (b, s), v in S.items() if b == a for c in v]  # noqa: E731
    base = S.get((99, 0), []) + al(100) + al(110); A = {}
    for nm, add in dict(base=[], H0=S.get((1, 0), []), H=al(1), Hnov=S.get((0, 0), []), a112=S.get((112, 0), []), a118=S.get((118, 0), []), a119=S.get((119, 0), []), a104=S.get((104, 0), []), a124=S.get((124, 0), []), a125=S.get((125, 0), []), a125x=al(125), a126=S.get((126, 0), []), a127=S.get((127, 0), []), a127x=al(127), a128=S.get((128, 0), []), a129=S.get((129, 0), []), a130=S.get((130, 0), []), a130x=al(130), a131=S.get((131, 0), []), a132=S.get((132, 0), [])).items():
        if time.time() - T0 > 1200: r.setdefault("skip", []).append(nm); continue
        nr = [np.linalg.norm(c[1]) for c in add]; x = rd["x"]
        q = dict(n=len(add), eff=float(np.mean([(c[1] @ x[c[0]] - c[2]) / max(v, 1e-12) for c, v in zip(add, nr)])) if add else None, nz=float(np.mean([len(c[0]) for c in add])) if add else None)
        if nm != "base" and not add: q["gain"] = A["base"]["gain"]
        elif not base + add: q["gain"] = 0.0
        else: h.setBasis(bs); b = bound(h, base + add, 300); q["gain"] = None if b is None or b[0] is None else b[0] - z0
        A[nm] = q
    return dict(r, A=A, bad=bad, nchk=n, sec=time.time() - T0)
def one(R, p):
    d = R / f"{p}_b"; subprocess.run([sys.executable, str(D / "run.py"), str(R), "1", p, "b"], env=dict(os.environ, PATHCMP_LIGHT="1"), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    fs = sorted(d.glob("*.ours"), key=lambda f: -f.stat().st_size)[:3]; o = []  # 成分に分かれる問題は大きい 3 つまで
    if not fs: o = [dict(p=p, pt="b", stem=None, err="点なし", run=json.load(open(d / "done.json")) if (d / "done.json").exists() else None)]
    for f in fs:
        q = subprocess.run([sys.executable, __file__, "ana", str(d), f.stem], capture_output=True, text=True, timeout=3600)
        l = q.stdout.strip().split("\n")[-1]; o.append(json.loads(l) if l.startswith("{") else dict(p=p, pt="b", stem=f.stem, err=q.stderr[-200:]))
    for f in list(d.glob("*.ours")) + list(d.glob("*.highs")):
        if f.stat().st_size > 2e7: f.unlink()  # 作り直せるので大きいものは残さない
    return o
if __name__ == "__main__":
    if sys.argv[1] == "ana": print(json.dumps(ana(sys.argv[2], sys.argv[3]))); sys.exit()
    R = Path(sys.argv[1]).resolve(); R.mkdir(parents=True, exist_ok=True); out = R / "wide.jsonl"; done = {json.loads(l)["p"] for l in open(out)} if out.exists() else set()
    J = [p for p in open(sys.argv[3]).read().replace(",", " ").split() if p not in done]
    def w(p):
        try: o = one(R, p)
        except Exception as e: o = [dict(p=p, pt="b", stem=None, err=repr(e)[:300])]
        with open(out, "a") as g: g.write("".join(json.dumps(r) + "\n" for r in o))
        print(p, [(r.get("stem"), r.get("err"), r.get("bad"), r.get("nchk"), round(r.get("sec", 0))) for r in o], flush=True)
    with ThreadPoolExecutor(int(sys.argv[2])) as ex: list(ex.map(w, J))
