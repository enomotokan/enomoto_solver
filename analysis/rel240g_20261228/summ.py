"""rel240g の集計: python summ.py [res の型=res_s*.jsonl] [1 回の上限の秒=600] [--fix = 測り直しの行で差し替える] [--own = 相対ギャップの定義をそろえない] [--hdrop = 下の回を「解けなかった」にする]
比は (秒 + 10) の相乗平均の比 (ENOMOTO / HiGHS、1 より小さければ ENOMOTO が速い)、[ ] は問題ごとの log の比の 95% 区間。解けない回は上限の秒。異常終了 (crash) も上限の秒で比に入れるが、「解けなかった」とは別の欄に数える (HEAD5 の指示)。killed は上限 + 300 秒を過ぎても止まらず run.py が打ち切った回で、解けない回に数える。
0 の時刻は、0 で回し直した行があればその行、なければ (1e-4 の回が差 0 で終わった・終わらなかった) 1e-4 の行をそのまま使う。"""
import collections, glob, json, math, sys
from pathlib import Path
from cfg import GAP, PHASES, PERM
ARGV = [a for a in sys.argv if a not in ("--fix", "--own", "--hdrop")]
D = Path(__file__).resolve().parent; PAT = ARGV[1] if len(ARGV) > 1 else "res_s*.jsonl"; TL = float(ARGV[2]) if len(ARGV) > 2 else 600.0; SH = 10.0
R = {}
for f in sorted(glob.glob(str(D / PAT))):
    for r in map(json.loads, open(f)): R[r["problem"], r["th"], r["perm"], r["solver"], r["gap"]] = r
FIXED = {}
if "--fix" in sys.argv:  # 測り直し (res_fix_s*.jsonl) の行で差し替える
    for f in sorted(glob.glob(str(D / "res_fix_s*.jsonl"))):
        for r in map(json.loads, open(f)): FIXED[r["problem"], r["th"], r["perm"], r["solver"], r["gap"]] = r
    print("差し替えた回 (元 → 測り直し):"); [print(" ", k, *[(x["status"], round(x.get("time") or -1, 1), x.get("objective"), x.get("bound"), x["rss_mb"]) if x else None for x in (R.get(k), r)]) for k, r in sorted(FIXED.items())]
    # 測り直しの 1e-4 が差 0 で終わったら、元の 0 の行は使わない
    [R.pop(k[:4] + (0.0,), None) for k in FIXED if k[4] == GAP and k[:4] + (0.0,) not in FIXED]; R.update(FIXED)
# 相対ギャップの定義をそろえる: ENOMOTO は |差| / max(1, |z|)、HiGHS は |差| / |z| (絶対 1e-6 以内なら終わる) なので、|z| < 1 では ENOMOTO が緩い差で終わる。
# HiGHS の定義で 1e-4 を超えたまま「最適」とした回は、0 での回し直しが終わった時刻に替える (1e-4 に届いた時刻の上限。途中の時刻は記録していない)。回し直しが最適でなければ「解けなかった」。
# 1e-4 の 1.001 倍までは丸めの端とみて替えない。
def loose(r): return r["status"] == "optimal" and None not in (r.get("objective"), r.get("bound")) and abs(r["objective"] - r["bound"]) > max(1e-6, 1.001 * GAP * abs(r["objective"]))
LOOSE = [] if "--own" in sys.argv else sorted(k for k, r in R.items() if k[4] == GAP and loose(r)); print("相対ギャップの定義をそろえた回:" if LOOSE else "相対ギャップの定義: 替えた回なし")
for k in LOOSE:
    z = R.get(k[:4] + (0.0,)); ch = z and z["status"] == "optimal" and "--hdrop" not in sys.argv
    print(" ", k, R[k]["time"], "→", z["time"] if ch else "解けなかった", "/ 差", R[k]["objective"], R[k]["bound"])
    R[k[:4] + (0.0,)] = z or dict(R[k], status="time_limit"); R[k] = dict(z if ch else R[k], gap=GAP, status="optimal" if ch else "time_limit")
PJ = json.loads((D / "problems.json").read_text()); SOLU = json.loads((D / "solu.json").read_text()); SETS = [("240 問", set(PJ["all"])), ("M 186 問", set(PJ["M"]))]
ok = lambda r: r["status"] in ("optimal", "infeasible")  # noqa: E731
sec = lambda r: min(r["time"], TL) if ok(r) else TL  # noqa: E731
same = lambda a, b, e: abs(a - b) <= e * max(1.0, abs(a), abs(b))  # noqa: E731
def get(p, th, q, w, g):
    a = R.get((p, th, q, w, GAP)); return (R.get((p, th, q, w, 0.0)) or a) if a and g == 0.0 else a
def ratio(ps, f, h):
    v = [math.log((sec(f(p)) + SH) / (sec(h(p)) + SH)) for p in ps]; n = len(v); m = sum(v) / n; se = (sum((x - m) ** 2 for x in v) / (n - 1) / n) ** .5 if n > 1 else float("nan")
    return f"{math.exp(m):.3f} [{math.exp(m - 1.96 * se):.3f}, {math.exp(m + 1.96 * se):.3f}]"
print(f"行 {len(R)}、台 {dict(collections.Counter(r['host'] + ' / ' + r['cpu'] for r in R.values()))}、版 {dict(collections.Counter(r['ver'] for r in R.values()))}")
odd = [(k, r["status"], r.get("rss_mb")) for k, r in R.items() if r["status"] not in ("optimal", "infeasible", "time_limit")]; print(f"そのほかの終わり方 {len(odd)} (crash = 異常終了、killed = 上限 + 300 秒で打ち切り。どちらも比には上限の秒):", *odd, sep="\n  ")
print("0 で回し直した回:", dict(collections.Counter(f"{k[1]}T perm{k[2]} {k[3]}" for k in R if k[4] == 0.0)))
VER = {th: "・".join(sorted({r["ver"][:10] for k, r in R.items() if k[1] == th and k[3] == "ours"})) for th in sorted({k[1] for k in R})}
TL_ = lambda th: f"{th}T ({VER.get(th) or '-'})"  # noqa: E731  表のスレッドの欄に ENOMOTO の版を添える
if len(VER) > 1: print("注意: 1T と 4T は ENOMOTO の版が違う。1T と 4T の差をスレッド数の効果と読まないこと。")
print("\n| スレッド | 並び | ギャップ | 集合 | 問題 | 比 | 解けた数 E / H | E だけ | H だけ | 異常終了 E / H |\n|---|---|---|---|---|---|---|---|---|---|")
bad_end = lambda r: r["status"] == "crash"  # noqa: E731
for th, q in PHASES:
    for g in (GAP, 0.0):
        for nm, S in SETS:
            ps = [p for p in sorted(S) if get(p, th, q, "ours", g) and get(p, th, q, "highs", g)]
            if len(ps) < 1: continue
            E, H = (lambda p: get(p, th, q, "ours", g)), (lambda p: get(p, th, q, "highs", g)); e = {p for p in ps if ok(E(p))}; h = {p for p in ps if ok(H(p))}
            print(f"| {TL_(th)} | {'並べ替え' if q else '元'} | {g:g} | {nm} | {len(ps)} | {ratio(ps, E, H)} | {len(e)} / {len(h)} | {len(e - h)} | {len(h - e)} | {sum(bad_end(E(p)) for p in ps)} / {sum(bad_end(H(p)) for p in ps)} |")
            if g == GAP and nm == "240 問": print(f"<!-- {th}T {q}: E だけ {sorted(e - h)} / H だけ {sorted(h - e)} -->")
print("\n| スレッド | 並び | ギャップ | 全部 | どちらかが解けた | 両方が解けた | 解けた数 E / H |\n|---|---|---|---|---|---|---|")
for th, q in PHASES:
    for g in (GAP, 0.0):
        ps = [p for p in PJ["all"] if get(p, th, q, "ours", g) and get(p, th, q, "highs", g)]
        if len(ps) < 2: continue
        E, H = (lambda p: get(p, th, q, "ours", g)), (lambda p: get(p, th, q, "highs", g)); e = {p for p in ps if ok(E(p))}; h = {p for p in ps if ok(H(p))}
        print(f"| {TL_(th)} | {'並べ替え' if q else '元'} | {g:g} | " + " | ".join(f"{ratio(sorted(x), E, H)} ({len(x)} 問)" if len(x) > 1 else "-" for x in (ps, e | h, e & h)) + f" | {len(e)} / {len(h)} |")
print("\n並べ替えでの遅れ (並べ替え / 元、同じソルバー・同じ台)\n| スレッド | ソルバー | 問題 | 比 | 解けた数 元 → 並べ替え | 片方だけ (元 / 並べ替え) | 比の log の標準偏差 |\n|---|---|---|---|---|---|---|")
for th in (4, 1):
    for w in ("ours", "highs"):
        ps = [p for p in PJ["all"] if get(p, th, 0, w, GAP) and get(p, th, PERM, w, GAP)]; mix = [p for p in ps if get(p, th, 0, w, GAP)["cpu"] != get(p, th, PERM, w, GAP)["cpu"]]; ps = [p for p in ps if p not in mix]
        if mix: print(f"<!-- {th}T {w}: 並びで CPU の型番が違うので外した {len(mix)} 問 {mix} -->")
        if len(ps) < 2: continue
        A, B = (lambda p: get(p, th, 0, w, GAP)), (lambda p: get(p, th, PERM, w, GAP)); v = [math.log((sec(B(p)) + SH) / (sec(A(p)) + SH)) for p in ps]; m = sum(v) / len(v)
        print(f"| {TL_(th)} | {w} | {len(ps)} | {ratio(ps, B, A)} | {sum(ok(A(p)) for p in ps)} → {sum(ok(B(p)) for p in ps)} | {sum(ok(A(p)) and not ok(B(p)) for p in ps)} / {sum(ok(B(p)) and not ok(A(p)) for p in ps)} | {(sum((x - m) ** 2 for x in v) / (len(v) - 1)) ** .5:.3f} |")
bad = []
for k, r in R.items():
    p, o, s = k[0], r.get("objective"), SOLU.get(k[0]); e = 1e-6 + 1.01 * k[4]
    if not s: continue
    if s["kind"] == "inf" and r["status"] == "optimal" or s["kind"] == "opt" and r["status"] == "infeasible": bad.append((k, r["status"], s))
    if s["kind"] == "opt" and r["status"] == "optimal" and o is not None and not same(o, s["value"], e): bad.append((k, o, s))
    if s["kind"] == "opt" and r.get("bound") is not None and r["bound"] > s["value"] + 1e-6 * max(1, abs(s["value"])) and r["status"] != "infeasible": bad.append((k, "下界", r["bound"], s))
print(f"\n既知の答えとの食い違い {len(bad)} 件", *bad, sep="\n  ")
sys.path.insert(0, str(D.parent / "bench_pos_20261202")); import pos; pos.D = D; M, V = pos.read_mitt()
print("\nMittelmann (2026-12-18 版、12 スレッド・7200 秒) の中での位置の見積もり。橋は手元の HiGHS 1.16.1 (4T) と Mittelmann の HiGHS (12 スレッド)")
for th, q in PHASES:
    ps = [p for p in PJ["all"] if p in M["highs"] and all(get(p, t, q, w, GAP) for t, w in ((4, "highs"), (th, "ours")))]
    if len(ps) < 150: print(f"  {th}T perm{q}: {len(ps)} 問しかそろっていないので出さない"); continue
    tgt = pos.sgm([sec(get(p, 4, q, "highs", GAP)) for p in ps]); at = lambda s, F: [min(M[s][p][0] / F, TL) if M[s][p][1] else TL for p in ps]; lo, hi = .01, 100.  # noqa: E731
    for _ in range(80):
        F = math.sqrt(lo * hi); lo, hi = (F, hi) if pos.sgm(at("highs", F)) > tgt else (lo, F)
    T = [(pos.sgm(at(s, F)), V[s], sum(t < TL for t in at(s, F))) for s in M] + [(pos.sgm([sec(get(p, t, q, w, GAP)) for p in ps]), f"手元 {w} {t}T", sum(ok(get(p, t, q, w, GAP)) for p in ps)) for t, w in {(4, "highs"), (th, "ours")}]; T.sort()
    print(f"\n{TL_(th)} {'並べ替え' if q else '元の並び'} ({len(ps)} 問、F = {F:.2f})\n| ソルバー | SGM | COPT 比 | 解けた (600 秒相当) |\n|---|---|---|---|"); [print(f"| {n} | {g:.1f} | {g / T[0][0]:.2f} | {c} |") for g, n, c in T]
