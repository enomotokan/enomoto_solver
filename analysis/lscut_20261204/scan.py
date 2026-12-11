"""ロットサイズの構造 (在庫の流れの行 + 段取りの VUB) を、元の問題の形だけで数える (段階 1): python scan.py [P] [240] > scan.txt
結果は scan.jsonl に 1 問 1 行で足す (途中から再開できる)。MPS は run_miplib_benchmark.fetch で .miplib_cache から取る。

検出 (閾値なし、形だけ):
- 在庫の列 s: 下限 0 の列で、等号の行にちょうど 2 回、符号が逆で絶対値が同じ係数で現れる列 (s_{t-1} が入る行と s_t が出る行をつなぐ)。
  (ほかの行に出てもよい。容量の行などに入ることがあるので、出現の数は等号の行だけで数える)
- 流れの行: 等号の行で、在庫の列を 1 本以上含み (在庫と未納 (backlog) の両方なら 4 本)、在庫の列でも 0-1 でもない「生産の列」x を
  1 本以上含むもの。需要は右辺 (定数) にあるとする。在庫の列が 3 本以上の行は backlog_rows に数える。
- 生産の列 x に段取りの VUB があるか: ある行が x − M y ≤ 0 (y は 0-1 の列、M > 0、2 列だけ) の形なら、x に段取り y がある。
- 鎖: 在庫の列で流れの行どうしをつないだ連結の成分。行どうしは在庫の列 1 本でつながる。鎖の長さ (期の数) T は成分の行の数。
  成分が 1 本の道 (各行が在庫の列を高々 2 本、両端は 1 本) なら「単純な鎖」。
数えるもの: 流れの行の数、そのうち生産の列に段取りの VUB がある行の数、鎖の数と長さ (T ≥ 2 の鎖)、単純な鎖の数。
"""
import gzip, json, os, sys
from collections import defaultdict
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts")); sys.path.insert(0, str(WT / "analysis/cbcimpl_20261029"))
import run_miplib_benchmark as rb  # noqa: E402

MAXBYTES = 600 * 2**20  # これより大きい MPS は読まない (手元の 16 GB で読むのが重い。結果には skip と書く)

def read_mps(path):
    rows = {}          # 行名 → 種類 (E/L/G/N)
    cols = {}          # 列名 → {行名: 係数}
    integ = set()
    lo, up = {}, {}
    sec = None; intm = False; obj = None
    with open(path, "rt", errors="replace") as f:
        for line in f:
            if not line.strip() or line[0] == "*": continue
            if line[0] not in " \t":
                w = line.split(); sec = w[0]; continue
            w = line.split()
            if sec == "ROWS":
                rows[w[1]] = w[0]
                if w[0] == "N" and obj is None: obj = w[1]
            elif sec == "COLUMNS":
                if len(w) >= 3 and w[1] == "'MARKER'":
                    intm = w[2] == "'INTORG'"; continue
                c = w[0]; d = cols.setdefault(c, {})
                if intm: integ.add(c)
                for i in range(1, len(w) - 1, 2):
                    d[w[i]] = float(w[i + 1])
            elif sec == "BOUNDS":
                t, c = w[0], w[2]; v = float(w[3]) if len(w) > 3 else None
                if t in ("UP",): up[c] = v
                elif t in ("LO",): lo[c] = v
                elif t == "FX": lo[c] = up[c] = v
                elif t == "FR": lo[c] = -1e30
                elif t == "MI": lo[c] = -1e30
                elif t == "BV": lo[c] = 0.0; up[c] = 1.0; integ.add(c)
                elif t == "LI": lo[c] = v; integ.add(c)
                elif t == "UI": up[c] = v; integ.add(c)
    for c in integ:  # MPS の慣習: マーカーの整数列で上限なしは 0-1 とは限らない。ここでは境界の欄だけで判定する
        pass
    return rows, cols, integ, lo, up, obj

def scan(path):
    rows, cols, integ, lo, up, obj = read_mps(path)
    byrow = defaultdict(dict)
    for c, d in cols.items():
        for r, v in d.items():
            if r != obj: byrow[r][c] = v
    def binary(c): return c in integ and lo.get(c, 0.0) == 0.0 and up.get(c, 1.0 if c in integ else 1e30) == 1.0
    eq = {r for r, k in rows.items() if k == "E"}
    # 段取りの VUB: 2 列の L 行 (または G 行の符号反転) で x の係数 > 0、y の係数 < 0、y は 0-1
    setup = set()
    for r, k in rows.items():
        d = byrow.get(r, {})
        if k not in ("L", "G") or len(d) != 2: continue
        (a, va), (b, vb) = d.items()
        if k == "G": va, vb = -va, -vb
        for x, vx, y, vy in ((a, va, b, vb), (b, vb, a, va)):
            if vx > 0 and vy < 0 and binary(y) and not binary(x): setup.add(x)
    # 在庫の列
    inv = {}
    for c, d in cols.items():
        if lo.get(c, 0.0) != 0.0: continue
        if binary(c): continue
        e = [(r, v) for r, v in d.items() if r in eq]
        if len(e) == 2 and e[0][1] == -e[1][1] and e[0][1] != 0:
            inv[c] = e
    # 流れの行: 在庫の列を含み、その「入る側」と同じ符号の非在庫・非 0-1 の列 (生産) を持つ
    flow = {}
    for c, e in inv.items():
        for r, v in e:
            flow.setdefault(r, []).append((c, v))
    good = {}
    for r, ss in flow.items():
        d = byrow[r]
        # 生産の列: 在庫の列でなく、0-1 でもない列 (段取りの VUB があれば印を付ける)。在庫の列 (在庫・未納) の本数は問わない
        prod = [c for c in d if c not in inv and not binary(c)]
        if not prod: continue
        good[r] = dict(inv=[c for c, _ in ss], prod=prod, setup=any(x in setup for x in prod), backlog=len(ss) > 2)
    # 鎖 (在庫の列でつながる good の行の連結成分)
    adj = defaultdict(set)
    for c, e in inv.items():
        rs = [r for r, _ in e if r in good]
        if len(rs) == 2: adj[rs[0]].add(rs[1]); adj[rs[1]].add(rs[0])
    seen = set(); chains = []
    for r in good:
        if r in seen: continue
        comp = []; st = [r]; seen.add(r)
        while st:
            u = st.pop(); comp.append(u)
            for w in adj[u]:
                if w not in seen: seen.add(w); st.append(w)
        if len(comp) >= 2:
            simple = all(len(adj[u]) <= 2 for u in comp) and sum(len(adj[u]) == 1 for u in comp) == 2
            chains.append(dict(T=len(comp), simple=simple, setup_rows=sum(good[u]["setup"] for u in comp)))
    return dict(nrows=len(rows), ncols=len(cols), inv=len(inv), flow_rows=len(good), flow_setup=sum(g["setup"] for g in good.values()),
                setup_vub=len(setup), chains=len(chains), chain_T=sorted((c["T"] for c in chains), reverse=True)[:10],
                simple=sum(c["simple"] for c in chains), backlog_rows=sum(g["backlog"] for g in good.values()),
                chains_with_setup=sum(c["setup_rows"] >= 2 for c in chains),
                periods_with_setup=sum(c["setup_rows"] for c in chains))

def main():
    sets = sys.argv[1:] or ["P", "240"]
    probs = []
    if "P" in sets:
        from probs import PROBS
        probs += list(PROBS)
    if "240" in sets:
        probs += json.load(open(WT / "analysis/rel240_20261202/problems.json"))["all"]
    out = D / "scan.jsonl"
    done = {json.loads(l)["problem"] for l in open(out)} if out.exists() else set()
    for p in dict.fromkeys(probs):
        if p in done: continue
        rec = {"problem": p}
        try:
            mps = rb.fetch(p, WT / ".miplib_cache")
            if mps.stat().st_size > MAXBYTES:
                rec["skip"] = f"{mps.stat().st_size >> 20} MB"
            else:
                rec.update(scan(mps))
        except Exception as e:
            rec["error"] = repr(e)
        with open(out, "a") as f: f.write(json.dumps(rec) + "\n")
        print(json.dumps(rec), flush=True)

if __name__ == "__main__":
    main()
