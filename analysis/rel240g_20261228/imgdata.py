"""rel240g の画像の元データ: python imgdata.py [--fix など summ.py の印]  → img_runs.csv (1 回 1 行)・img_summary.json (画像に載せる数)
数え方は summ.py をそのまま使う (相対ギャップの定義をそろえた値、秒は 600 で頭打ち、0 の時刻は回し直しの行)。4T と 1T は ENOMOTO の版が違うので、画像でも版を並べて書くこと。
解なし: 実行可能な問題 (solu.json で inf でないもの) を解けず、解の値が残っていない回。killed・crash は中身が分からないので解なしに入れず、別に数える。
主ギャップ: 両方とも解けず、どちらも killed・crash でなく、最適値の分かっている問題で |z - z*| / max(|z|, |z*|) の平均 (解なし・符号違いは 1。rel240e と同じ)。"""
import contextlib, csv, io, json, math, sys
with contextlib.redirect_stdout(io.StringIO()): import summ as S
from cfg import GAP, PHASES
dead = lambda r: r["status"] in ("killed", "crash")  # noqa: E731
def pgap(z, zs):
    if z is None: return 1.0
    if abs(z - zs) <= 1e-9 * max(1.0, abs(z), abs(zs)): return 0.0
    return 1.0 if z * zs < 0 else min(1.0, abs(z - zs) / max(abs(z), abs(zs)))
sgm = lambda v: math.exp(sum(math.log(x + S.SH) for x in v) / len(v)) - S.SH  # noqa: E731
rows, out = [], []
for th, q in PHASES:
    for g in (GAP, 0.0):
        ps = [p for p in S.PJ["all"] if all(S.get(p, th, q, w, g) for w in ("ours", "highs"))]
        if not ps: continue
        G = lambda p, w: S.get(p, th, q, w, g)  # noqa: E731, B023
        both = [p for p in ps if not any(S.ok(G(p, w)) or dead(G(p, w)) for w in ("ours", "highs")) and S.SOLU.get(p, {}).get("kind") == "opt"]
        o = dict(threads=th, order="perm" if q else "orig", gap=g, problems=len(ps), complete=len(ps) == len(S.PJ["all"]), ratio_ci=S.ratio(ps, lambda p: G(p, "ours"), lambda p: G(p, "highs")), gap_problems=len(both))
        for w in ("ours", "highs"):
            z = [G(p, w) for p in ps]
            o[w] = dict(ver=S.VER[th] if w == "ours" else "1.16.1", solved=sum(map(S.ok, z)), solved_after_limit=[p for p in ps if S.ok(G(p, w)) and G(p, w)["time"] > S.TL], sgm=round(sgm([S.sec(r) for r in z]), 1),
                no_solution=sum(not S.ok(G(p, w)) and not dead(G(p, w)) and G(p, w).get("objective") is None and S.SOLU.get(p, {}).get("kind") != "inf" for p in ps), killed=sum(r["status"] == "killed" for r in z), crash=sum(r["status"] == "crash" for r in z),
                primal_gap=round(sum(pgap(G(p, w).get("objective"), S.SOLU[p]["value"]) for p in both) / len(both), 4) if both else None)
            rows += [dict(problem=p, threads=th, order=o["order"], gap=g, solver=w, ver=o[w]["ver"], status=r["status"], solved=int(S.ok(r)), sec=round(S.sec(r), 2), raw_time=r.get("time"), objective=r.get("objective"), bound=r.get("bound"), first=r.get("first")) for p, r in zip(ps, z)]
        out.append(o)
with open(S.D / "img_runs.csv", "w", newline="") as f: c = csv.DictWriter(f, list(rows[0])); c.writeheader(); c.writerows(rows)
(S.D / "img_summary.json").write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n")
for o in out: print(o["threads"], o["order"], o["gap"], o["problems"], o["ratio_ci"], "主ギャップの対象", o["gap_problems"], *[(w, {k: v for k, v in o[w].items() if k != "ver"}) for w in ("ours", "highs")], sep=" | ")
