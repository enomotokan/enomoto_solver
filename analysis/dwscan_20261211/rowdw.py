"""DWSCAN の追加: 行だけの群 G_row (ROWSYMH、analysis/rowsymh_20261210) が「ブロック (列の塊) の並べ替え」として働くかを、
DW の構造の検出 (scan.py の採った分解: つなぐ行・列 + ブロック、同じ形のブロックの組) と突き合わせる。

使い方 (リポジトリの根で、ENOMOTO_MIP_ROWSYMH_DUMP の入った版を入れてから): python analysis/dwscan_20261211/rowdw.py [問題 ...]
既定の問題は rowsymh の G_row > G の 16 問 (spread16.txt)。
1. 各問題を ENOMOTO_MIP_ROWSYMH=d・ENOMOTO_MIP_ROWSYMH_DUMP で 1 スレッドで解き始め、木の問題 (prob.mps) と G_row・G の生成元
   (grow.txt・g.txt) ができたら止める (畳み込みは止める。scan.py の前処理の後の行列と同じ条件)。
2. その prob.mps に scan.py と同じ検出をかけ、採った分解のブロックを列に割り当てる。
3. 生成元ごとに、動かす列のブロックを見て分ける:
   - 塊の入れ替え: 動かす列を含むブロックがどれも、丸ごと別の 1 つのブロックに写る
   - 塊の中: 動かす列がどれも自分のブロックの中に留まる
   - 混在: 上の 2 つだけからなる
   - 崩す: あるブロックの列が、2 つ以上のブロック、または縁に分かれて写る (分解と合わない)
   - 縁だけ: 動かす列がどれもブロックの外 (つなぐ列・主問題だけの列)
4. 塊の入れ替えで結ばれるブロックの組 (G_row のブロックの軌道) と、指紋で同じ形とした組 (ident) が一致するかを数える。
結果は rowdw.jsonl に 1 問 1 行。
"""
import json, os, subprocess, sys, time
from collections import Counter
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
WT = HERE.parents[1]
sys.path.insert(0, str(HERE))
import scan as S  # noqa: E402

OUT = Path(os.environ.get("DWSCAN_PRE", "/home/user/dwscan_pre")) / "rowdw"
DEF = (WT / "analysis/rowsymh_20261210/spread16.txt").read_text().split()


def dump(p, tl=300):
    d = OUT / p
    d.mkdir(parents=True, exist_ok=True)
    for f in ("prob.mps", "grow.txt", "g.txt"):
        (d / f).unlink(missing_ok=True)
    env = dict(os.environ, ENOMOTO_MIP_FOLD="0", ENOMOTO_MIP_ROWSYMH="d", ENOMOTO_MIP_ROWSYMH_DUMP=str(d))
    t0 = time.time()
    with open(d / "log.txt", "w") as lf:
        pr = subprocess.Popen([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(WT / ".miplib_cache" / f"{p}.mps"),
                               "--time-limit", str(tl), "--threads", "1"], stdout=lf, stderr=subprocess.STDOUT, env=env)
        while time.time() - t0 < tl + 30 and pr.poll() is None and not (d / "g.txt").exists():
            time.sleep(0.2)
        time.sleep(0.5)
        if pr.poll() is None:
            pr.kill()
            pr.wait()
    return d if (d / "g.txt").exists() else None


def gens(f):
    return [np.array(l.split(), dtype=np.int64) for l in open(f) if l.strip()]


def classify(gs, blk):
    """blk[j] = 元の列 j のブロック (0 以上)、-1 = ブロックの外 (つなぐ列・主問題だけ・除いた列)。"""
    kinds = Counter()
    edges = set()
    for g in gs:
        mv = np.nonzero(g != np.arange(len(g)))[0]
        if len(mv) == 0:
            continue
        b0, b1 = blk[mv], blk[g[mv]]
        inb = b0 >= 0
        if not inb.any():
            kinds["縁だけ"] += 1
            continue
        whole = intra = broken = 0
        for b in np.unique(b0[inb]):
            sel = b0 == b
            tgt = np.unique(b1[sel])
            if len(tgt) == 1 and tgt[0] == b:
                intra += 1
            elif len(tgt) == 1 and tgt[0] >= 0 and (blk == b).sum() == sel.sum():
                whole += 1
                edges.add((int(b), int(tgt[0])))
            else:
                broken += 1
        out_moves = int((~inb).sum())  # ブロックの外の列も一緒に動かすか
        k = "崩す" if broken else "混在" if (whole and intra) else "塊の入れ替え" if whole else "塊の中"
        kinds[k + ("+縁" if out_moves else "")] += 1
    return kinds, edges


def one(p):
    t0 = time.time()
    d = dump(p)
    if d is None:
        return dict(problem=p, error="no dump")
    rec, Q, kept = S.scan(p, "pre", path=d / "prob.mps", keep=True)
    G, Gr = gens(d / "g.txt"), gens(d / "grow.txt")
    out = dict(problem=p, n=rec["n"], m=rec["m"], g_gens=len(G), grow_gens=len(Gr), t=round(time.time() - t0, 1))
    if kept is None:
        out["decomp"] = None
        return out
    b = rec["best"]
    out["decomp"] = {k: b[k] for k in ("how", "nblocks", "link_rows_frac", "link_cols_frac", "white", "ident_largest", "ident_groups", "ident_top")}
    N = len(Gr[0]) if Gr else (len(G[0]) if G else 0)
    m = Q["m"]
    lab, ub_ = kept["_lab"], kept["_ub"]
    colin = np.zeros(Q["n"], bool)
    keep = ~kept["_LR"][Q["ri"]] & ~kept["_LC"][Q["ci"]]
    colin[Q["ci"][keep]] = True
    blk = np.full(N, -1, np.int64)
    jj = np.nonzero(colin)[0]
    blk[Q["colidx"][jj]] = np.searchsorted(ub_, lab[m + jj])
    grp = kept["_grp"]
    for nm, gs in (("grow", Gr), ("g", G)):
        kinds, edges = classify(gs, blk)
        out[nm + "_kinds"] = dict(kinds)
        # 塊の入れ替えで結ばれるブロックの組 (G の/ G_row のブロックの軌道) と、指紋の同じ形の組
        par = list(range(len(ub_)))

        def f(x):
            while par[x] != x:
                par[x] = par[par[x]]
                x = par[x]
            return x
        for a, c in edges:
            par[f(a)] = f(c)
        orb = Counter(f(x) for x in range(len(ub_)))
        moved_blocks = {x for e in edges for x in e}
        same = sum(1 for a, c in edges if grp[a] == grp[c])
        identb = {i for i in range(len(ub_)) if (grp == grp[i]).sum() >= 2}
        out[nm + "_blockmaps"] = len(edges)
        out[nm + "_blockmaps_same_fingerprint"] = same
        out[nm + "_block_orbits"] = sorted([c for c in orb.values() if c >= 2], reverse=True)[:8]
        out[nm + "_ident_blocks_moved"] = f"{len(identb & moved_blocks)}/{len(identb)}"
    return out


if __name__ == "__main__":
    probs = sys.argv[1:] or DEF
    res = HERE / "rowdw.jsonl"
    done = {json.loads(l)["problem"] for l in open(res)} if res.exists() else set()
    for p in probs:
        if p in done:
            continue
        try:
            r = one(p)
        except Exception as ex:
            r = dict(problem=p, error=repr(ex)[:300])
        with open(res, "a") as fo:
            fo.write(json.dumps(r, ensure_ascii=False) + "\n")
        print(json.dumps(r, ensure_ascii=False), flush=True)
