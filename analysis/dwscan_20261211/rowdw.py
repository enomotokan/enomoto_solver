"""DWSCAN の追加: 行だけの群 G_row (ROWSYMH、analysis/rowsymh_20261210) が「ブロック (列の塊) の並べ替え」として働くかを、
DW の構造の検出 (scan.py の採った分解: つなぐ行・列 + ブロック、同じ形のブロックの組) と突き合わせる。

使い方 (リポジトリの根で、ENOMOTO_MIP_ROWSYMH_DUMP の入った版を入れてから): python analysis/dwscan_20261211/rowdw.py [問題 ...]
既定の問題は rowsymh の G_row > G の 16 問 (spread16.txt)。
1. 各問題を ENOMOTO_MIP_ROWSYMH=d・ENOMOTO_MIP_ROWSYMH_DUMP で 1 スレッドで解き始め、木の問題 (prob.mps) と G_row・G の生成元
   (grow.txt・g.txt) ができたら止める (畳み込みは止める。scan.py の前処理の後の行列と同じ条件)。
2. その prob.mps に scan.py と同じ検出をかけ、採った分解のブロックを列に割り当てる。
3. 群の側だけで、生成元ごとに塊を作る: 行の置換を行の指紋 (列の番号と係数、左右辺) で復元し、動かす列と動かす行の 2 部グラフの
   連結成分を塊とする。分け方は gen_blocks の説明 (塊の入れ替え / 列の入れ替え / 塊の中 / 混在)。
4. 行つきの塊を入れ替える生成元の「動かない行で塊の列を含む行」をまとめてつなぐ行とし、群から導いた分解を作る (grow_decomp)。
5. 行つきの塊の写しが、scan.py の採った分解で「別のブロックへ、同じ指紋 (同じ形) のブロックへ」の写しになっているかを数える。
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


def row_perm(P, g):
    """生成元 g (列の置換) が引き起こす行の置換を、行の指紋 (列の番号と係数の和、左右辺) で復元する。見つからない行は -1。"""
    U = np.uint64
    ri, ci, va = P["ri"], P["ci"], P["va"]
    with np.errstate(over="ignore"):
        hv = S._fh(va)
        base = S._mix(S._fh(P["rl"]) ^ S._mix(S._fh(P["ru"]) + U(3)))
        s0 = base.copy(); np.add.at(s0, ri, S._mix(ci.astype(U) * U(1000003) ^ hv))
        s1 = base.copy(); np.add.at(s1, ri, S._mix(g[ci].astype(U) * U(1000003) ^ hv))
    order = np.argsort(s0, kind="stable")
    pos = np.searchsorted(s0[order], s1)
    pos = np.minimum(pos, len(order) - 1)
    rp = order[pos]
    rp[s0[rp] != s1] = -1
    # 同じ指紋の行が複数あると同じ行に写すことがある (同じ行どうしなので差し支えない)。動かない行はそのまま
    same = s0 == s1
    rp[same] = np.nonzero(same)[0]
    return rp


def gen_blocks(P, g):
    """生成元 g の塊: 動かす列と動かす行の 2 部グラフの連結成分。
    戻り値 (種類, つなぐ行 (動かない行で、行つきの塊の列を含む), 行つきの塊の写し [(列の配列, 像の列の配列)], 行の失敗)。
    種類: 塊の入れ替え (行つきの塊が丸ごと別の塊に写る)、列の入れ替え (動かす列がどれも動かない行にだけ現れる。
    同じ行に同じ係数で入る列どうしの交換)、塊の中 (塊が自分に写る)、混在。"""
    m, n = P["m"], P["n"]
    ri, ci = P["ri"], P["ci"]
    mc = g != np.arange(n)
    rp = row_perm(P, g)
    bad = int((rp < 0).sum())
    mr = (rp != np.arange(m)) & (rp >= 0)
    e = mc[ci] & mr[ri]
    lab = S.components(m + n, ri[e], m + ci[e])
    cols = np.nonzero(mc)[0]
    if len(cols) == 0:
        return "なし", np.zeros(m, bool), [], bad
    hasrow = np.zeros(m + n, bool)
    hasrow[lab[ri[e]]] = True
    cl, il = lab[m + cols], lab[m + g[cols]]
    swaps, colswap, intra = [], 0, 0
    link = np.zeros(m, bool)
    for c in np.unique(cl):
        sel = cl == c
        t = np.unique(il[sel])
        if len(t) == 1 and t[0] == c:
            intra += 1
        elif not hasrow[c]:
            colswap += 1
        elif len(t) == 1:
            swaps.append((cols[sel], g[cols[sel]]))
            # つなぐ行: 動かない行で、この塊の列を含むもの
            cs = np.zeros(n, bool); cs[cols[sel]] = True
            link[ri[cs[ci] & ~mr[ri]]] = True
    parts = [k for k, v in (("塊の入れ替え", swaps), ("列の入れ替え", colswap), ("塊の中", intra)) if v]
    k = parts[0] if len(parts) == 1 else "混在(" + "+".join(parts) + ")" if parts else "ほか"
    return k, link, swaps, bad


def one(p):
    t0 = time.time()
    d = dump(p)
    if d is None:
        return dict(problem=p, error="no dump")
    P = S.read_mps(d / "prob.mps")
    G, Gr = gens(d / "g.txt"), gens(d / "grow.txt")
    out = dict(problem=p, n=P["n"], m=P["m"], g_gens=len(G), grow_gens=len(Gr))
    # 1. 生成元ごとの塊の写し方 (群の側だけで決まる)
    kinds = Counter()
    LRg = np.zeros(P["m"], bool)
    badrows = 0
    allswaps = []
    for g in Gr:
        k, link, sw, bad = gen_blocks(P, g)
        kinds[k] += 1
        badrows += bad
        LRg |= link
        allswaps += sw
    out["grow_kinds"] = dict(kinds)
    out["rowperm_failed_rows"] = badrows
    # 2. scan.py の検出 (採った分解)
    rec, Q, kept = S.scan(p, "pre", path=d / "prob.mps", keep=True)
    b = rec.get("best")
    out["scan"] = None if not b else {k: b[k] for k in ("how", "nblocks", "link_rows_frac", "link_cols_frac", "white", "ident_largest", "ident_groups")}
    # 3. 群から導いた分解: 塊を入れ替える生成元のつなぐ行をまとめてつなぐ行にし、残りの連結成分をブロックにする
    LRq = LRg[Q["rowidx"]]
    if LRq.any():
        e = S.evaluate(Q, LRq, np.zeros(Q["n"], bool), want_blocks=True)
        idb = S.identical_blocks(Q, e) if e["nblocks"] else dict(ident_largest=0, ident_groups=0, ident_top=[])
        out["grow_decomp"] = {k: (round(e[k], 4) if isinstance(e[k], float) else e[k]) for k in
                              ("nblocks", "link_rows_frac", "white", "nz_in_blocks", "nz_largest_block", "blk_rows") if k in e}
        out["grow_decomp"].update({k: idb[k] for k in ("ident_largest", "ident_groups", "ident_top")})
        if b:
            # 採った分解のつなぐ行との重なり (Jaccard) と、群のつなぐ行が採った分解のつなぐ行に入る割合
            LRs = kept["_LR"]
            inter, uni = int((LRs & LRq).sum()), int((LRs | LRq).sum())
            out["link_jaccard"] = round(inter / max(uni, 1), 3)
            out["grow_link_in_scan_link"] = round(inter / max(int(LRq.sum()), 1), 3)
    # 4. 行つきの塊の写しが、採った分解のブロックの写しになっているか: 塊の列 (ブロックに入る列) がどれも 1 つのブロック b に、
    #    像の列がどれも別の 1 つのブロック b' に入り、b と b' の指紋が同じ (同じ形のブロック) か
    out["row_block_swaps"] = len(allswaps)
    if b and allswaps:
        lab, ub_, grp = kept["_lab"], kept["_ub"], kept["_grp"]
        # G_row は目的を見ないので、目的を除いた指紋 (同じ実行可能集合のブロック) でも比べる
        grp0 = S.identical_blocks(dict(Q, cost=np.zeros(Q["n"])), kept)["_grp"]
        idb0 = Counter(grp0.tolist())
        out["scan_ident_nocost"] = {"largest": max(idb0.values()), "groups": len(idb0)}
        m = Q["m"]
        keepnz = ~kept["_LR"][Q["ri"]] & ~kept["_LC"][Q["ci"]]
        colin = np.zeros(Q["n"], bool); colin[Q["ci"][keepnz]] = True
        blk = np.full(P["n"], -1, np.int64)
        jj = np.nonzero(colin)[0]
        blk[Q["colidx"][jj]] = np.searchsorted(ub_, lab[m + jj])
        c = Counter()
        for a_, b_ in allswaps:
            ba, bb = np.unique(blk[a_]), np.unique(blk[b_])
            if len(ba) == 1 and len(bb) == 1 and ba[0] >= 0 and bb[0] >= 0 and ba[0] != bb[0]:
                c["別のブロックへ・同じ指紋" if grp[ba[0]] == grp[bb[0]] else
                  "別のブロックへ・目的を除けば同じ指紋" if grp0[ba[0]] == grp0[bb[0]] else "別のブロックへ・指紋が違う"] += 1
            elif len(ba) == 1 and len(bb) == 1 and ba[0] == bb[0] and ba[0] >= 0:
                c["同じブロックの中"] += 1
            elif (ba < 0).all() and (bb < 0).all():
                c["縁の中"] += 1
            else:
                c["分解をまたぐ"] += 1
        out["row_block_swaps_vs_scan"] = dict(c)
    out["t"] = round(time.time() - t0, 1)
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
