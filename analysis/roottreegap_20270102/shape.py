"""A の表: python3 shape.py → shape.md。ts.json (ts.py)、publog.json (根の始めの LP)、def4.jsonl、oracle の res.jsonl (最適値つき 4T 600 秒の終わりの値) から。
閉じ % = (下界 − z0) / (最適 − z0)。z0 = COPT・HiGHS・当方の根の最初の LP の値の一番低いもの (問題ごとに 1 つ、全部のソルバーに同じ物差し)。
上がりの分け (1 行ごとの上がりを、先に当たった型に入れる): 再 = 再スタートの行から 3 行以内 (ログに書いてあるソルバーだけ) / 解 = 解が良くなった行から 3 行以内 (解が最適の 10% 以内に入ったときだけ。悪い解は数えない)
/ 跳 = 1 行で 10 点以上 / 始 = 木の最初の 100 節 / 根 = 根で少しずつ / 木 = 木で少しずつ / 閉 = 木に入った後の、解き終えた最後の行。前処理 = z0 から最初の LP の値までの分。"""
import json
from common import *
T = json.load(open(D / "ts.json")); PL = json.load(open(D.parent / "oracle_20261231/struct/publog.json")); K = ["再", "解", "跳", "始", "根", "木", "閉"]
OR = {r["problem"]: r["result"] for r in map(json.loads, open(D.parent / "oracle_20261231/res.jsonl")) if r["arm"] == "opt"}
DF = {r["problem"]: r["result"] for r in map(json.loads, open(D / "def4.jsonl"))} if (D / "def4.jsonl").exists() else {}
def z0(p): return min(v for v in (PL[p]["copt"]["lp"]["bound"], (PL[p]["highs"].get("lp") or {}).get("bound"), OR[p]["root_lp_value"]) if v is not None)
def pct(p, v): return 100 * (v - z0(p)) / (OPT[p] - z0(p))
def steps(p, R):
    a = {k: 0.0 for k in K} | {"前": 0.0}; J = []; cur = None; ri = si = -99; inc = None; o = OPT[p]; i = -1
    for r in R:
        t, n, _, lb, ub, fl = r[:6]
        if "R" in fl: ri = i + 1
        if ub is not None and (inc is None or ub < inc - 1e-9 * max(1, abs(inc))):
            inc = ub
            if ub - o <= 0.1 * max(abs(o), 1e-9): si = i + 1
        if lb is None or pct(p, lb) < -1e-6: continue
        i += 1; c = min(pct(p, lb), 100.0)
        if cur is None: cur = c; a["前"] = max(c, 0); continue
        d = c - cur
        if d <= 0: continue
        k = "閉" if r is R[-1] and n > 0 and c >= 99.99 else "再" if 0 <= i - ri < 3 else "解" if 0 <= i - si < 4 else "跳" if d >= 10 else "始" if 1 <= n <= 100 else "根" if n == 0 else "木"
        a[k] += d; cur = c; J.append((d, k, t, n, c, inc))
    return a, sorted(J, key=lambda e: -e[0])[:2], cur or 0.0
def reach(R, v, eps):
    for r in R:
        if r[3] is not None and r[3] >= v - eps: return r
    return None
def main():
    L = ["## 表 1: 下界の上がりの内訳 (隙間の %)", "", "| 問題 | ソルバー | 前処理 | 再 | 解 | 跳 | 始 | 根 | 木 | 閉 | 計 | 一番大きい上がり (点、型、秒、節 → 閉じ %) |", "|---|---|---|---|---|---|---|---|---|---|---|---|"]; S = {}
    for p in B + C:
        for s, nm in (("copt", "COPT"), ("optverse", "Optverse"), ("highs", "HiGHS"), ("scip", "SCIP"), ("ours_def", "当方 4T")):
            R = T[p].get(s) or []
            if not R: continue
            a, J, c = steps(p, R); S.setdefault(s, {})[p] = a
            L.append(f"| {short(p)} | {nm} | {a['前']:.0f} | " + " | ".join(f"{a[k]:.0f}" if a[k] >= .5 else "·" for k in K) + f" | {c:.0f} | " + "、".join(f"{d:.0f} {k} {t:g}s {n}節→{q:.0f}" for d, k, t, n, q, _ in J if d >= 3) + " |")
    L += ["", "## 表 2: ソルバーごとの、型の平均 (22 問、点)", "", "| ソルバー | 前 | " + " | ".join(K) + " |", "|---|" + "---|" * 8]
    for s, v in S.items(): L.append(f"| {s} ({len(v)} 問) | " + " | ".join(f"{sum(a[k] for a in v.values()) / len(v):.1f}" for k in ["前"] + K) + " |")
    for nm, DD, tl in (("当方の既定 4T", DF, None), ("当方に最適値を渡した 4T 600 秒 (oracle)", OR, 600)):
        L += ["", f"## 表 3: {nm} の終わりの下界に、COPT (12T) は何節・何秒で着くか", "", "秒の比 = 節の比 × 1 節の秒の比 (1 節の秒は木に入ってからの分)。根で着く = 節 0。", "", "| 問題 | 当方の終わり: 閉じ % / 節 / 秒 | COPT が同じ下界: 節 / 秒 (根の終わり 閉じ % / 秒) | 節の比 | 1 節の秒の比 | 木の秒の比 | 型 |", "|---|---|---|---|---|---|---|"]
        for p in B + C:
            if p not in DD: continue
            q = DD[p]; v = q["bound"]; R = T[p]["copt"]; r = reach(R, v, 1e-7 * max(1, abs(v))); rt = [x for x in R if x[1] == 0 and x[3] is not None][-1]; root = f"{pct(p, rt[3]):.0f} / {rt[0]:g}"; us = f"{pct(p, v):.0f} / {q['nodes']} / {q['time']:.0f}"
            if r is None: L.append(f"| {short(p)} | {us} | 着かない ({root}) |  |  |  | 当方が上 |"); continue
            if r[1] == 0: L.append(f"| {short(p)} | {us} | 0 / {r[0]:g} ({root}) | — | — | — | 根で着く |"); continue
            tt = max(r[0] - rt[0], .01); t_our = T[p].get("ours_def") if DD is DF else None; ot = q["time"] - (next((x[0] for x in t_our if x[1] > 0), 0) if t_our else 0); nr = q["nodes"] / r[1]; L.append(f"| {short(p)} | {us} | {r[1]} / {r[0]:g} ({root}) | {nr:.2g} | {(ot / max(q['nodes'], 1)) / (tt / r[1]):.2g} | {ot / tt:.2g} | {'節の数' if nr >= 3 and nr >= (ot / max(q['nodes'], 1)) / (tt / r[1]) else '1 節の秒'} |")
    L += ["", "## 表 4: 節の数と秒をそろえた閉じ % (COPT 12T / 当方の既定 4T)", "", "節 0 = 根の終わり。— = その前に解き終えた、または 120 秒でそこまで進んでいない。台もスレッドの数も違うので、秒の列は目安。", "", "| 問題 | 節 0 | 100 | 500 | 1000 | 2000 | 5000 | 20000 | 10 秒 | 30 秒 | 60 秒 | 120 秒 |", "|---|" + "---|" * 11]
    for p in B + C:
        def at(R, k, x):
            v = [r for r in R if r[3] is not None and r[k] <= x]
            return f"{max(0, min(100, pct(p, max(r[3] for r in v)))):.0f}" if v and (R[-1][k] >= x or k == 0 and x == 120) else "—"
        L.append(f"| {short(p)} | " + " | ".join(f"{at(T[p]['copt'], k, x)} / {at(T[p]['ours_def'], k, x)}" for k, x in [(1, n) for n in (0, 100, 500, 1000, 2000, 5000, 20000)] + [(0, s) for s in (10, 30, 60, 120)]) + " |")
    (D / "shape.md").write_text("\n".join(L) + "\n"); print("\n".join(L))
if __name__ == "__main__": main()
