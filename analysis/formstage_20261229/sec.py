"""../reform_20261229/3_psplit/sec.py の写し。既定 (def) と試作 (ps = 環境変数 PSE "A=B,C=D"、既定 ENOMOTO_MIP_FORMSTAGE=f) の秒を、1 本ずつ交互に比べる (../1_flowsplit/sec.py をこの比べ用に直したもの)。
PROBS="問題 ..." TH=1 python3 sec.py run <版の python/> <結果.jsonl> <秒> <並び x1.1,x1.2,x1.3,q1.1,q2.1 (並び.種)>  /  python3 sec.py sum <結果.jsonl> <秒>
並べ替え (q1・q2) は .miplib_cache に無ければ analysis/frac_20261226/permute_mps.py で作り、両腕とも ENOMOTO_MIP_REORDER=0 で走らせる。<結果.jsonl>.pause があれば、次の問題の前で待つ (待っている間は .paused がある)。"""
import json, math, os, subprocess, sys, time
R = os.path.abspath(os.path.dirname(os.path.abspath(__file__)) + "/../.."); ARMS = {"def": {}, "ps": dict(x.split("=") for x in os.environ.get("PSE", "ENOMOTO_MIP_FORMSTAGE=f").split(","))}
if sys.argv[1] == "run":
    P, O, TL, QS = sys.argv[2], sys.argv[3], float(sys.argv[4]), sys.argv[5].split(","); PR = os.environ["PROBS"].split() if "PROBS" in os.environ else [p for p in json.load(open(R + "/analysis/lcggain_20261208/p58.json"))]; TH = os.environ.get("TH", "1")
    done = {(d["p"], d["q"], d["arm"], d["tl"], d["th"]) for d in map(json.loads, open(O))} if os.path.exists(O) else set()
    for iq, q in enumerate(QS):
        w, seed = q.split(".")
        for i, p in enumerate(PR):
            while os.path.exists(O + ".pause"):  # 問題の区切りで止める口 (push などの間)
                open(O + ".paused", "w").close(); time.sleep(2)
            if os.path.exists(O + ".paused"): os.remove(O + ".paused")
            f = f"{R}/.miplib_cache/{p}{'' if w == 'x1' else '__' + w}.mps"
            if not os.path.exists(f): subprocess.run([sys.executable, "-I", f"{R}/analysis/frac_20261226/permute_mps.py", f"{R}/.miplib_cache/{p}.mps", f, w[1:]], check=True)
            for a in (("def", "ps") if (i + iq) % 2 else ("ps", "def")):
                if (p, q, a, TL, TH) in done: continue
                env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
                env.update(OPENBLAS_NUM_THREADS="1", PYTHONHASHSEED="0", PYTHONPATH=P, ENOMOTO_T_MIP_SEED=seed, **ARMS[a], **({} if w == "x1" else {"ENOMOTO_MIP_REORDER": "0"}))
                r = subprocess.run([sys.executable, f"{R}/analysis/rel240g_20261228/worker.py", "ours", f, str(TL), TH, "1e-4"], env=env, capture_output=True, text=True, cwd="/")
                d = next((json.loads(l) for l in reversed(r.stdout.splitlines()) if l.startswith("{")), {"status": "crash", "err": r.stderr[-400:]})
                x = dict(p=p, q=q, arm=a, tl=TL, th=TH, **{k: d.get(k) for k in ("status", "time", "nodes", "objective", "bound", "err")})
                open(O, "a").write(json.dumps(x, ensure_ascii=False) + "\n"); print(p, q, a, x["status"], x["time"], x["nodes"], flush=True)
    print("RUNDONE")
else:
    TL = float(sys.argv[3]); D = {}; T = {}
    for d in map(json.loads, open(sys.argv[2])):
        if d["tl"] == TL: D[d["p"], d["q"], d["arm"]] = d
        if d["status"] not in ("optimal", "time_limit"): print("異常", d)
    t = lambda d: min(d["time"], TL) if d["status"] == "optimal" else TL
    for p, q, a in D:
        if a == "def" and (p, q, "ps") in D: T.setdefault(p, []).append((D[p, q, "def"], D[p, q, "ps"]))
    al = []
    for p, v in T.items():
        z = [d["objective"] for e in v for d in e if d["status"] == "optimal"]
        if z and max(z) - min(z) > 2e-4 * max(1, abs(z[0])): print("目的値の食い違い", p, z)
        l = [math.log((t(b) + 10) / (t(a) + 10)) for a, b in v]; al += l
        print(f"{p:22s} 比 {math.exp(sum(l) / len(l)):.3f}  解けた {sum(a['status'] == 'optimal' for a, _ in v)} → {sum(b['status'] == 'optimal' for _, b in v)} / {len(v)}  " + "  ".join(f"{a['q']} {t(a):.1f}→{t(b):.1f}" + ("" if a["status"] == b["status"] == "optimal" else f" (下界 {a['bound']:.6g}→{b['bound']:.6g})" if a["bound"] is not None and b["bound"] is not None else "") for a, b in v))
    print(f"全部 {len(al)} 組 比 (10 秒ずらしの幾何平均) {math.exp(sum(al) / len(al)):.3f}")
