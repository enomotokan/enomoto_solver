"""集計: python analysis/proofinfer_20261208/summ.py [res_s0.jsonl] → 標準出力 (Markdown)。
- t*・解けたか・証明の秒は analysis/lcgproof_20261207/summ.py と同じ (既知の最適値に着いた最初の時刻、証明の秒 = T − t*)。
- 腕ごとに def と比べる: 解けた数、全体の秒のずらし 10 秒の幾何平均比 [95%]、証明の秒の幾何平均比 (両方解けて t* のある組、+1 秒でずらす)。
- 証明の段 (t* の後) の LCG の専用スレッド (診断 LCGPROOF、0 番のスレッドが読んだ値): 矛盾、学んだ節、LCG が回った秒、木で LCG の節が
  矛盾に使われた数 (lcg_conf) と締めに使われた数 (lcg_tight)。腕ごとの和 (t* のある回)。
- LIFTEXPL の数え (lift・all の腕): 出どころ (木・LCG) ごと、説明した行の種類ごとの [説明を試した数、持ち上げた説明の数、外した変更、弱めた変更]。
- 誤答: 既知の値との不一致、同じ組の def との最適値の不一致・最適と実行不能の衝突。"""
import collections, io, contextlib, json, math, re, sys
from pathlib import Path
D = Path(__file__).resolve().parent
LP = D.parent / "lcgproof_20261207"
sys.path.insert(0, str(LP))
_argv = sys.argv; sys.argv = [sys.argv[0], str(LP / "res_s0.jsonl")]
with contextlib.redirect_stdout(io.StringIO()):
    import summ as S  # noqa: E402
sys.argv = _argv
R = {}
for l in open(sys.argv[1] if len(sys.argv) > 1 else D / "res_s0.jsonl"):
    if l.strip():
        r = json.loads(l); R[(r["problem"], r["cfg"], r["seed"])] = r
ARMS = [a for a in ("def", "tpool", "lift", "clsimp", "scceq", "linlearn", "all") if any(c == f"{a}_t4" for (_, c, _) in R)]


def rows(r):
    out = []
    for l in (r["result"].get("lcg") or {}).get("proof") or []:
        f = l.split(); tag = f[2]; f = f[3:]
        out.append((tag, {f[i]: f[i + 1] for i in range(0, len(f) - 1, 2)}))
    return out


def num(d, k):
    try: return float(d.get(k, 0))
    except ValueError: return 0.0


def after(r, to):
    """t* の後の差 (最後の求解の中で。再スタートで数が戻ったら前を 0 にする)"""
    rs = rows(r)
    if not rs: return None
    a = None; prev = None
    for tag, d in rs:
        if prev is not None and num(d, "nodes") < num(prev, "nodes"): a = None
        if num(d, "t") <= to: a = d
        prev = d
    e = rs[-1][1]; a = a or {}
    return {k: num(e, k) - num(a, k) for k in ("lcgt_conf", "lcgt_learned", "lcgt_secs", "lcgt_parked", "lcg_conf", "lcg_tight", "lcgt_len_sum", "lcgt_obj_conf")}


bad = []
print("# 推論の強化を証明の段で測る (4T、種 1・2、300 秒)\n")
print("| 腕 | 組 | 解けた (def → 腕) | 全体の秒の比 [95%] | 証明の秒の比 (組) |")
print("|---|---:|---|---|---|")
for arm in ARMS:
    N, B = f"{arm}_t4", "def_t4"
    keys = sorted({(p, s) for (p, c, s) in R if c == N and (p, B, s) in R})
    if not keys: continue
    byp = collections.defaultdict(list)
    for p, s in keys: byp[p].append(s)
    lg = [sum(math.log((S.T(R[(p, N, s)]) + 10) / (S.T(R[(p, B, s)]) + 10)) for s in ss) / len(ss) for p, ss in byp.items()]
    n = len(lg); m = sum(lg) / n
    h = 1.96 * (sum((x - m) ** 2 for x in lg) / (n - 1)) ** 0.5 / n ** 0.5 if n > 1 else float("nan")
    pl = []
    for p, s in keys:
        a, b = R[(p, N, s)], R[(p, B, s)]
        ta, tb = S.topt(a), S.topt(b)
        if ta is not None and tb is not None and S.solved(a) and S.solved(b):
            pl.append(math.log((S.T(a) - ta + 1) / (S.T(b) - tb + 1)))
    pr = f"{math.exp(sum(pl) / len(pl)):.3f} ({len(pl)})" if pl else "-"
    na = sum(S.solved(R[(p, N, s)]) for p, s in keys); nb = sum(S.solved(R[(p, B, s)]) for p, s in keys)
    print(f"| {arm} | {len(keys)} | {nb} → {na} | {math.exp(m):.3f} [{math.exp(m - h):.3f}, {math.exp(m + h):.3f}] | {pr} |")
    for p, s in keys:
        a, b = R[(p, N, s)], R[(p, B, s)]
        oa, ob = a["result"].get("objective"), b["result"].get("objective")
        if arm != "def" and S.st(a) == S.st(b) == "optimal" and oa is not None and ob is not None and not S.same(oa, ob): bad.append(f"{p} {N} 種{s}: {oa} 対 def {ob}")
        if arm != "def" and {S.st(a), S.st(b)} == {"optimal", "infeasible"}: bad.append(f"{p} {N} 種{s}: {S.st(a)} 対 def {S.st(b)}")
        so = S.SOLU.get(p)
        if so and so.get("kind") == "opt" and S.st(a) == "optimal" and oa is not None and not S.same(oa, so["value"]): bad.append(f"{p} {N} 種{s}: {oa} 対 既知 {so['value']}")
        if so and so.get("kind") == "inf" and S.st(a) == "optimal": bad.append(f"{p} {N} 種{s}: optimal 対 既知 実行不能")
        if so and so.get("kind") == "opt" and S.st(a) == "infeasible": bad.append(f"{p} {N} 種{s}: infeasible 対 既知 {so['value']}")
print()
print("### 問題ごと (「T / 証明の秒」、種 1・種 2。「未」は 300 秒で解けていない、証明の秒は t* から)\n")
print("| 問題 | " + " | ".join(ARMS) + " |")
print("|---|" + "---|" * len(ARMS))
for p in sorted({p for (p, c, s) in R}):
    cells = []
    for arm in ARMS:
        xs = []
        for s in (1, 2):
            r = R.get((p, f"{arm}_t4", s))
            if not r: xs.append("—"); continue
            to = S.topt(r)
            xs.append(f"{S.T(r):.0f}{'' if S.solved(r) else '未'}/{'-' if to is None else f'{S.T(r) - to:.0f}'}")
        cells.append("・".join(xs))
    print(f"| {p} | " + " | ".join(cells) + " |")
print()
print("### 証明の段 (t* の後) の LCG の専用スレッドと木 (t* のある回の和)\n")
print("| 腕 | 回 | LCG が回った秒 / 木の役で待った秒 | 矛盾 | 目的の行の矛盾 | 学んだ節 (平均の長さ) | 木で LCG の節が矛盾に / 締めに |")
print("|---|---:|---|---:|---:|---|---|")
for arm in ARMS:
    Sm = collections.defaultdict(float); n = 0
    for (p, c, s), r in R.items():
        if c != f"{arm}_t4": continue
        to = S.topt(r)
        if to is None: continue
        d = after(r, to)
        if d is None: continue
        n += 1
        for k, v in d.items(): Sm[k] += v
    if not n: continue
    ln = Sm["lcgt_len_sum"] / Sm["lcgt_learned"] if Sm["lcgt_learned"] else float("nan")
    print(f"| {arm} | {n} | {Sm['lcgt_secs']:.0f} / {Sm['lcgt_parked']:.0f} | {Sm['lcgt_conf']:.0f} | {Sm['lcgt_obj_conf']:.0f} | {Sm['lcgt_learned']:.0f} ({ln:.1f}) | {Sm['lcg_conf']:.0f} / {Sm['lcg_tight']:.0f} |")
print()
print("### LIFTEXPL の数え (lift・all の腕、回の和。[説明を試した数, 持ち上げた説明, 外した変更, 弱めた変更])\n")
KIND = ["row", "obj_prop", "proof_prop", "obj_conflict", "proof_conflict"]
JP = {"row": "問題の行", "obj_prop": "目的の行の伝播", "proof_prop": "証明・カットの行の伝播", "obj_conflict": "目的の行の矛盾から", "proof_conflict": "証明の行の矛盾から"}
pat = re.compile(r"MIP: LIFTEXPL (tree|lcg) by kind \[explains, lifted, dropped, weakened\]: row (\[.*?\]) obj_prop (\[.*?\]) proof_prop (\[.*?\]) obj_conflict (\[.*?\]) proof_conflict (\[.*?\])")
for arm in ("lift", "all"):
    if arm not in ARMS: continue
    acc = {src: {k: [0, 0, 0, 0] for k in KIND} for src in ("tree", "lcg")}; n = 0
    for (p, c, s), r in R.items():
        if c != f"{arm}_t4": continue
        got = False
        for l in (r["result"].get("lcg") or {}).get("lines") or []:
            m = pat.search(l)
            if not m: continue
            got = True
            for k, v in zip(KIND, m.groups()[1:]):
                for i, x in enumerate(json.loads(v)): acc[m.group(1)][k][i] += x
        n += got
    print(f"**{arm}** ({n} 回)\n")
    print("| 出どころ | " + " | ".join(JP[k] for k in KIND) + " |")
    print("|---|" + "---|" * len(KIND))
    for src in ("tree", "lcg"):
        print(f"| {'木' if src == 'tree' else 'LCG'} | " + " | ".join(str(acc[src][k]) for k in KIND) + " |")
    print()
print(f"誤答・食い違い {len(bad)}: {bad[:30]}")
