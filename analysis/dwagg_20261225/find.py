"""同じ実行可能集合のブロックを持つ分解を探す: python3 find.py 問題 ... → find.jsonl (1 問 1 行、良い順に 5 つ)。
採る条件: 仲間のいる (同じ実行可能集合のブロックが 2 つ以上ある) ブロックに非零の 3 割以上が入る。並べる順は白 (縁とブロックに入らない面積)。
METIS の分割は使わない (依頼の対象外)。"""
import json, sys, time
import common as C
out = C.HERE / "find.jsonl"
done = {json.loads(l)["problem"] for l in open(out)} if out.exists() else set()
for p in sys.argv[1:]:
    if p in done or not (C.S.PRE / f"{p}.mps.gz").exists():
        continue
    t0 = time.time()
    try:
        Q = C.load(p)
        L = []; n = 0
        for how, LR in C.link_candidates(Q):
            n += 1
            d = C.describe(Q, LR)
            if d and d["same_nz"] >= 0.3:
                L.append(dict(how=how, **d))
        L.sort(key=lambda d: -d["white"])
        # 同じ形の分解 (ブロックの数とつなぐ行の数が同じ) は 1 つに
        seen, T = set(), []
        for d in L:
            k = (d["nblocks"], d["link_rows"])
            if k not in seen:
                seen.add(k); T.append(d)
        r = dict(problem=p, m=Q["m"], n=Q["n"], nnz=len(Q["ri"]), tried=n, found=len(T), best=T[:5], secs=round(time.time() - t0, 1))
    except Exception as e:  # noqa: BLE001
        r = dict(problem=p, error=repr(e)[:300])
    with open(out, "a") as f:
        f.write(json.dumps(r, ensure_ascii=False) + "\n")
    b = (r.get("best") or [{}])[0]
    print(p, r.get("m"), r.get("n"), r.get("tried"), r.get("found"), {k: b.get(k) for k in ("how", "nblocks", "link_rows", "same_nz", "feas_top", "agg_blocks", "blk_rows", "blk_cols", "kinds")} if b else r.get("error", "なし"), r.get("secs"), flush=True)
