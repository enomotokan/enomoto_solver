"""集計: python3 summ.py <結果.jsonl> [出力.md]。閉じた差の割合 = (腕の値 − 今のカットの腕の値) ÷ (最適値 − その点の LP の値)"""
import json, re, sys
from pathlib import Path
R = Path(__file__).resolve().parents[3]; best = {}
for l in (R / "analysis/coll2017_20261219/raw/miplib2017-v38.solu").read_text().split("\n"):
    m = re.match(r"=(opt|best)=\s+(\S+)\s+(\S+)", l)
    if m: best[m[2]] = float(m[3])
SRC = {0: "ほか", 1: "元の行", 5: "足し合わせ (HiGHS 型)", 6: "足し合わせ (M-W 型)", 7: "単体表", 9: "網", 15: "未分類"}
rows, fail, dep = [], [], {}
tot = {k: [0, 0.0, 0, 0, 0] for k in ("one", "two", "bnd")}
last = {}
FE = {k: bool(v and v[0]) for k, v in json.loads((Path(__file__).parent / "solfeas.json").read_text()).items()}
badp, skipped, nosol = [], [0, 0], set()
for l in open(sys.argv[1]): r = json.loads(l); last[r["p"], r["pt"]] = r
for (p, pt), r in sorted(last.items()):
    q = r.get("r")
    if not q or "err" in q: fail.append((p, pt, r["rc"], (q or {}).get("err") or r.get("tail", "")[-90:].replace("\n", " "))); continue
    for k in tot:
        a = q[k]
        # 渡した解がこの問題で実行可能でない時は検査に数えない (暫定解の分も分けられないので、まとめて外す)
        ck = (a["checked"], a["bad"]) if FE.get(p, True) else (0, 0)
        if not FE.get(p, True): skipped[0] += a["checked"]; skipped[1] += a["bad"]
        if ck[1]: badp.append((p, pt, k, ck, q["worst"]))
        for i, v in enumerate((a["calls"], a["gen_s"], *ck, a["cuts1"])): tot[k][i] += v
    for P, s, w, n, one, cut, dm, da in q["depth"]:
        d = dep.setdefault((pt, P, w, s), [0] * 5)
        for i, v in enumerate((n, one, cut, dm, da)): d[i] += v
    z = [q[k]["z"] for k in ("one", "two", "bnd")]; m = min(map(len, z))
    if m == 0: fail.append((p, pt, q["stop"], f"1 回目が時間内に終わらない (元の式 {q['bases']})")); continue
    zs = best.get(p); g = None
    if zs is not None:
        g = q["sign"] * zs - q["z0"]
        # 成分に分かれた問題 (検査用の解と列の数が合わない) は最適値と比べられない
        if g <= 1e-9 * (1 + abs(zs)): g = 0.0
    f = lambda a: a / g if g else None
    typ = "0-1 だけ" if q["nint"] == q["nbin"] else "一般整数あり"
    rows.append(dict(p=p, pt=pt, typ=typ, cont=q["ncont"] > 0, rnd=m, stop=q["stop"], g=g, one=f(z[0][m-1] - q["z0"]), two1=f(z[1][0] - z[0][0]), two=f(z[1][m-1] - z[0][m-1]), bnd1=f(z[2][0] - z[0][0]), bnd=f(z[2][m-1] - z[0][m-1]), dbg=q["dbg"], n=q["n"], bases=q["bases"], bad=q["two"]["bad"] + q["bnd"]["bad"] + q["one"]["bad"], rst=q["restarts"]))
o = []
pr = lambda *a: o.append(" ".join(map(str, a)))
F = lambda v: "—" if v is None else f"{v:+.4f}"
for pt in ("a", "b"):
    X = [r for r in rows if r["pt"] == pt]
    if not X: continue
    pr(f"\n## 点 ({pt}): 測れた {len(X)} 問 (最適値と比べられる {sum(bool(r['g']) for r in X)} 問)\n")
    pr("| 種類 | 型 | 問題 | 上乗せ ≥ 0.01 | ≥ 0.001 | ≤ −0.001 | ≤ −0.01 | 平均 |\n|---|---|---|---|---|---|---|---|")
    for k, nm in (("two1", "2 段、1 回目"), ("two", "2 段、最後の回"), ("bnd1", "範囲、1 回目"), ("bnd", "範囲、最後の回")):
        for t in ("0-1 だけ", "一般整数あり"):
            V = [r[k] for r in X if r["typ"] == t and r["g"]]
            if V: pr(f"| {nm} | {t} | {len(V)} | {sum(v >= .01 for v in V)} | {sum(v >= .001 for v in V)} | {sum(v <= -.001 for v in V)} | {sum(v <= -.01 for v in V)} | {sum(V)/len(V):+.4f} |")
    pr("\n上乗せか損が 0.001 以上の問題:\n\n| 問題 | 型 | 連続 | 回 | 今のカットの分 | 2 段 1 回目 | 2 段 最後 | 範囲 1 回目 | 範囲 最後 | 検査の解 |\n|---|---|---|---|---|---|---|---|---|---|")
    for r in sorted(X, key=lambda r: -max(r["two"] or 0, r["bnd"] or 0, r["two1"] or 0, r["bnd1"] or 0)):
        if r["g"] and max(abs(r[k]) for k in ("two", "bnd", "two1", "bnd1")) >= .001: pr(f"| {r['p']} | {r['typ']} | {'有' if r['cont'] else '無'} | {r['rnd']} | {F(r['one'])} | {F(r['two1'])} | {F(r['two'])} | {F(r['bnd1'])} | {F(r['bnd'])} | {r['dbg']} |")
pr("\n## 深さ (元の式の数で割った割合)\n\n| 点 | 見た所 | 新しい式 | 出どころ | 元の式 | 今のカットが切る | 新しい式が切る | 今の c-MIR より深い | 今の全部より深い |\n|---|---|---|---|---|---|---|---|---|")
for (pt, P, w, s), d in sorted(dep.items()): pr(f"| {pt} | {['今の点', '今のカットを足した点'][P]} | {['', '2 段', '範囲'][w]} | {SRC.get(s, s)} | {d[0]} | " + " | ".join(f"{100*v/d[0]:.2f}%" for v in d[1:]) + " |")
pr("\n## 手間と検査\n\n| 種類 | 式の回数 | 秒 | 1 式あたり (µs) | 検査した式 | 切った式 |\n|---|---|---|---|---|---|")
for k, nm in (("one", "今の生成器"), ("two", "2 段"), ("bnd", "範囲")): a = tot[k]; pr(f"| {nm} | {a[0]} | {a[1]:.1f} | {1e6*a[1]/max(a[0],1):.1f} | {a[2]} | {a[3]} |")
pr(f"\n渡した解が実行可能でない問題 ({', '.join(k for k, v in FE.items() if not v)}) は外した (検査 {skipped[0]}、うち「切った」{skipped[1]})。\n切った式のある問題: {badp or 'なし'}")
pr("\n## 測れなかったもの\n"); [pr(f"- {p} ({pt}): {a} {b}") for p, pt, a, b in fail]
pr("\n検査の解の状態:", {k: sum(r["dbg"] == k for r in rows) for k in ("in", "outside", "none")})
t = "\n".join(o); print(t)
if len(sys.argv) > 2: Path(sys.argv[2]).write_text(f"# 集計 ({Path(sys.argv[1]).name}、summ.py)\n" + t + "\n")
