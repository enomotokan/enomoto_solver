"""ブロックを見つける手間 (P58): python3 detect.py 問題 ... → detect.jsonl。読み込みは含めない。HiGHS の根の LP (前処理の後の問題、1 スレッド) も同じ台で測る。
t_all = 全部の候補 (型・非零の数・その組)、t_con = 行の型だけ。numpy の試作の秒なので、組み込んだときの秒ではない。"""
import json, sys, time
import common as C, dw
out = C.HERE / "detect.jsonl"
done = {json.loads(l)["problem"] for l in open(out)} if out.exists() else set()
for p in sys.argv[1:]:
    if p in done or not (C.S.PRE / f"{p}.mps.gz").exists():
        continue
    Q = C.load(p); r = dict(problem=p, m=Q["m"], n=Q["n"], nnz=len(Q["ri"]))
    if r["nnz"]:
        t = time.time(); t_con = None; n = nc = 0; found = fcon = 0; best = None
        for how, LR in C.link_candidates(Q):
            if not how.startswith("constype") and t_con is None:
                t_con = time.time() - t
            d = C.describe(Q, LR); n += 1; ok = bool(d and d["same_nz"] >= 0.3); found += ok
            if how.startswith("constype"):
                nc += 1; fcon += ok
            if ok and (best is None or d["white"] > best["white"]):
                best = dict(how=how, **d)
        t_all = time.time() - t
        h = dw.lp_model(Q); h.setOptionValue("time_limit", 600.0); t = time.time(); h.run(); t_lp = time.time() - t
        r.update(t_all=round(t_all, 4), t_con=round(t_all if t_con is None else t_con, 4), tried=n, tried_con=nc, found=found, found_con=fcon, best=best, t_lp_highs=round(t_lp, 4))
    open(out, "a").write(json.dumps(r, ensure_ascii=False, default=float) + "\n")
    print({k: v for k, v in r.items() if k != "best"}, (best or {}).get("how") if r["nnz"] else "空", flush=True)
