"""秒の測り: python bench.py 出力.jsonl 上限秒 スレッド 種,種 並べ替え,並べ替え 腕,腕 問題 ...  直列、腕は続けて交互。済みは飛ばす。
並べ替えの種 (240・241 など) は analysis/reform の決まりどおり両腕 ENOMOTO_MIP_REORDER=0 で、MPS を行・列とも混ぜて解く (種 1)。空なら元の並びだけ"""
import json, os, subprocess, sys, time, random
D = os.path.dirname(os.path.abspath(__file__)); R = D + "/../../.."; C = R + "/.miplib_cache/"; SRC = os.environ.get("MTZ_SRC", "/home/user/es_mtz2")
out, tl, th, seeds, qs, arms = sys.argv[1], sys.argv[2], sys.argv[3], *[[x for x in v.split(",") if x] for v in sys.argv[4:7]]
have = {(r["p"], r["th"], r["cond"], r["arm"]) for r in map(json.loads, open(out))} if os.path.exists(out) else set()
def perm(p, q):
    f = f"{C}{p}.q{q}.mps"
    if not os.path.exists(f):
        import highspy, numpy as np
        h = highspy.Highs(); h.setOptionValue("output_flag", False); h.readModel(C + p + ".mps"); lp = h.getLp(); g = random.Random(int(q)); n, m = lp.num_col_, lp.num_row_; cp, rp = list(range(n)), list(range(m)); g.shuffle(cp); g.shuffle(rp); inv = np.argsort(rp)
        a = lp.a_matrix_; st, ix, v = np.array(a.start_), np.array(a.index_), np.array(a.value_); S, I, V = [0], [], []
        for j in cp:
            r = sorted(zip(inv[ix[st[j]:st[j + 1]]], v[st[j]:st[j + 1]])); I += [int(i) for i, _ in r]; V += [float(x) for _, x in r]; S.append(len(I))
        it = list(lp.integrality_); lo, up, co, rl, ru = map(np.array, (lp.col_lower_, lp.col_upper_, lp.col_cost_, lp.row_lower_, lp.row_upper_)); lp.col_names_ = []; lp.row_names_ = []
        lp.col_lower_, lp.col_upper_, lp.col_cost_, lp.row_lower_, lp.row_upper_ = lo[cp], up[cp], co[cp], rl[rp], ru[rp]; lp.integrality_ = [it[j] for j in cp]; a.start_, a.index_, a.value_ = np.array(S), np.array(I), np.array(V); lp.a_matrix_ = a
        k = highspy.Highs(); k.setOptionValue("output_flag", False); k.passModel(lp); k.writeModel(f)
    return f
for p in sys.argv[7:]:
    for cond in ["s" + s for s in seeds] + ["q" + q for q in qs]:
        if cond != "s1" and os.path.exists(out) and not os.environ.get("MTZ_NOSKIP"):  # 種 1 で全部の腕が時間切れなら、残りの種・並べ替えは飛ばす
            z = [r["status"] for r in map(json.loads, open(out)) if (r["p"], r["th"], r["cond"]) == (p, int(th), "s1") and r["arm"] in arms]
            if len(z) == len(arms) and all(v == "time_limit" for v in z): print(p, cond, "skip", flush=True); continue
        if os.environ.get("MTZ_STOP3") and cond in ["s" + s for s in seeds[3:]]:  # 最初の 3 種が両腕とも全部時間切れなら打ち切る (README の 3.10)
            z = [r["status"] for r in map(json.loads, open(out)) if r["p"] == p and r["th"] == int(th) and r["cond"] in ["s" + s for s in seeds[:3]] and r["arm"] in arms]
            if len(z) == 3 * len(arms) and all(v == "time_limit" for v in z): print(p, cond, "stop3", flush=True); continue
        for a in arms:
            if (p, int(th), cond, a) in have: continue
            env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}; env.update(PYTHONPATH=SRC + "/python", OPENBLAS_NUM_THREADS="1", ENOMOTO_T_MIP_SEED=cond[1:] if cond[0] == "s" else "1")
            if a != "def": env["ENOMOTO_MIP_MTZ"] = a  # 既定が s になったので、元の腕も 0 を明示する (def は札なし)
            f = C + p + ".mps"
            if cond[0] == "q": f = perm(p, cond[1:]); env["ENOMOTO_MIP_REORDER"] = "0"
            o = subprocess.run([sys.executable, R + "/analysis/rel240g_20261228/worker.py", "ours", f, tl, th, "1e-4"], env=env, capture_output=True, text=True); L = [l for l in o.stdout.splitlines() if l.startswith("{")]
            r = dict(p=p, th=int(th), cond=cond, arm=a, tl=float(tl), **(json.loads(L[-1]) if L else dict(status="crash", err=o.stderr[-300:]))); open(out, "a").write(json.dumps(r, ensure_ascii=False) + "\n"); print(p, cond, a, r["status"], r.get("objective"), r.get("bound"), r.get("nodes"), round(r.get("time") or -1, 1), flush=True)
