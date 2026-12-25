"""sidebyside の集計: python analysis/sidebyside_20261224/summ.py [N] → 標準出力 (README の表の元)。
- 読む行: res_*.jsonl (Gkoa の res_s0.jsonl は無作為の順の 1 番目から、2 台目 (SBQUOT、HEAD5 12-24) は 121 番目から、4 台目 (FVQq、res_FVQq.jsonl、HEAD5 12-25) は 61 番目から前へ進める。ファイルは台ごとに分ける)。問題ごとに、4 本 (def_t1・highs_t1・def_t4・highs_t4) が同じ boot (台) でそろった組を使う
  (そろった組が複数あれば後の boot の組)。分担表の順 (無作為の順) の 1 番目と 121 番目のそれぞれから前へ見て、4 本がそろっていない最初の問題の
  手前までを標本にする (4 つの続き: 1〜60 番目、61〜120 番目、121〜180 番目、181〜240 番目を合わせたもの。どの続きも無作為な標本)。表の問題数は 1 番目からの続き、61 番目から、121 番目から、181 番目からの順に数える。
- 20 問ごと (と今そろっている所まで) に、def / highs の (秒 + 10) の相乗平均の比、問題ごとの log の比の 95% 区間 (1.96 × 標準誤差)、
  解けた数、片方だけ解けた問題を 1T・4T で出す。N を渡せば初めの N 問だけ。
- 状態: highs の "Time limit reached" は時間切れ。killed・crash・not_solved は解けない回として上限 600 秒で数える (rel240d と同じ)。
- 解けた数え方 (HEAD5 12-25 13:34): 600 秒以内に終わった回だけを解けたと数える (両ソルバーとも同じ)。過ぎて optimal・infeasible を返した回は
  解けていない扱いで、「600 秒を過ぎて終わった回」の行に出す。
- 食い違い: solu.json (rel240c) との不一致と、同じ問題・スレッドの def と highs の最適値の不一致・最適と実行不能の衝突。"""
import collections, json, math, sys
from pathlib import Path
D = Path(__file__).resolve().parent
TL, SH = 600.0, 10.0
ARMS = ["def_t1", "highs_t1", "def_t4", "highs_t4"]
ORDER = json.loads((D / "shards.json").read_text())["order"]
SOLU = json.loads((D.parent / "rel240c_20261204" / "solu.json").read_text())
byb = collections.defaultdict(dict)  # (問題, boot) → {cfg: 行}
bseq = []
import glob
LINES = [l for g in sorted(glob.glob(str(D / "res_*.jsonl"))) for l in Path(g).read_text().splitlines()]
for l in LINES:
    if not l.strip(): continue
    r = json.loads(l)
    # 上限 600 秒の行だけ (res_tl1800_Ei45.jsonl の 1800 秒の行は別の比べ、Ei45 12-25)
    if r.get("tl", TL) != TL: continue
    if str(r["result"].get("status") or "").lower() in ("crash", "fetch_error") and r["result"].get("returncode") != -9: continue
    byb[(r["problem"], r.get("boot"))][r["cfg"]] = r
    if r.get("boot") not in bseq: bseq.append(r.get("boot"))
G = {}
for (p, b), g in byb.items():
    if all(a in g for a in ARMS) and (p not in G or bseq.index(b) > bseq.index(G[p][0])):
        G[p] = (b, g)
STARTS = [0, 60, 120, 180]  # 各台の続きの始まり (0 から数えて。1 台目 1 番目、4 台目 61 番目、2 台目 121 番目、3 台目 181 番目)。各続きは次の始まりの手前で止まる
runs = []
for k, s0 in enumerate(STARTS):
    s1 = STARTS[k + 1] if k + 1 < len(STARTS) else len(ORDER)
    seg = []
    for p in ORDER[s0:s1]:
        if p not in G: break
        seg.append(p)
    runs.append(seg)
print("、".join(f"{s0 + 1} 番目からの続き {len(seg)} 問" for s0, seg in zip(STARTS, runs)))
done = [p for seg in runs for p in seg]


def st(r):
    s = str(r["result"].get("status") or "").lower()
    return "time_limit" if s == "time limit reached" else s
def solved(r): return st(r) in ("optimal", "infeasible") and (r["result"].get("time") or 0) <= TL
def t(r): return min(r["result"].get("time") or TL, TL) if solved(r) else TL
def num(v): return v if isinstance(v, (int, float)) and math.isfinite(v) else None
def obj(r): return num(r["result"].get("objective"))
def same(a, b): return abs(a - b) <= 1e-6 * max(1.0, abs(a), abs(b))


def ratio(pairs):
    n = len(pairs)
    d = [math.log(a + SH) - math.log(b + SH) for a, b in pairs]
    m = sum(d) / n
    se = math.sqrt(sum((x - m) ** 2 for x in d) / (n - 1) / n) if n > 1 else float("nan")
    return math.exp(m), math.exp(m - 1.96 * se), math.exp(m + 1.96 * se)


print(f"そろった組 {len(G)} 問、標本 {len(done)} 問 (240 問中)")
boots = collections.Counter((G[p][0], G[p][1]["def_t1"].get("cpu"), G[p][1]["def_t1"].get("boot_at")) for p in done)
for (b, cpu, at), n in boots.items(): print(f"  台 boot {str(b)[:8]} ({cpu}、起動 {at} UTC): {n} 問")
vers = collections.Counter(G[p][1][a].get("ver") for p in done for a in ARMS)
print(f"  版 {dict(vers)}")
odd = [(p, a, st(G[p][1][a])) for p in done for a in ARMS if st(G[p][1][a]) in ("", "crash", "killed", "error", "not_solved")]
print(f"  crash・killed・not_solved {len(odd)} (解けない回として数える): {odd}")
late = [(p, a, round(G[p][1][a]["result"]["time"], 2)) for p in done for a in ARMS if st(G[p][1][a]) in ("optimal", "infeasible") and not solved(G[p][1][a])]
print(f"  600 秒を過ぎて終わった回 (解けていない扱い) {len(late)}: {late}")
Ns = [int(sys.argv[1])] if len(sys.argv) > 1 else sorted({n for n in range(20, len(done) + 1, 20)} | ({len(done)} if done else set()))
print("\n| 問題数 | 1T 比 [95% 区間] | 1T 解けた数 (当方 対 HiGHS) | 4T 比 [95% 区間] | 4T 解けた数 |\n|---:|---|---|---|---|")
for n in Ns:
    P = done[:n]
    cells = []
    for th in ("t1", "t4"):
        pr = [(t(G[p][1][f"def_{th}"]), t(G[p][1][f"highs_{th}"])) for p in P]
        r = ratio(pr)
        sa = sum(solved(G[p][1][f"def_{th}"]) for p in P); sb = sum(solved(G[p][1][f"highs_{th}"]) for p in P)
        cells += [f"{r[0]:.3f} [{r[1]:.3f}, {r[2]:.3f}]", f"{sa} 対 {sb}"]
    print(f"| {n} | " + " | ".join(cells) + " |")
P = done[:Ns[-1]] if Ns else []
for th in ("t1", "t4"):
    oa = [p for p in P if solved(G[p][1][f"def_{th}"]) and not solved(G[p][1][f"highs_{th}"])]
    ob = [p for p in P if solved(G[p][1][f"highs_{th}"]) and not solved(G[p][1][f"def_{th}"])]
    print(f"\n{th} 当方だけ解けた {len(oa)}: " + ", ".join(f"{p} ({t(G[p][1][f'def_{th}']):.0f}s)" for p in oa))
    print(f"{th} HiGHS だけ解けた {len(ob)}: " + ", ".join(f"{p} ({t(G[p][1][f'highs_{th}']):.0f}s)" for p in ob))
bad = []
for p in P:
    sol = SOLU.get(p)
    for a in ARMS:
        r = G[p][1][a]; o = obj(r)
        if not sol: continue
        if sol["kind"] == "inf" and (st(r) == "optimal" or o is not None): bad.append(f"{p} {a}: 既知は実行不能なのに {st(r)} {o}")
        if sol["kind"] == "opt" and st(r) == "infeasible": bad.append(f"{p} {a}: 既知の最適値 {sol['value']} があるのに実行不能")
        if sol["kind"] == "opt" and st(r) == "optimal" and o is not None and not same(o, sol["value"]): bad.append(f"{p} {a}: 最適値 {o} が既知の {sol['value']} と違う")
        if sol["kind"] in ("opt", "best") and o is not None and sol["value"] is not None and o < sol["value"] - 1e-6 * max(1.0, abs(sol["value"])):
            bad.append(f"{p} {a}: 解 {o} が既知の値 {sol['value']} より良い (MIPLIB は最小化)")
    for th in ("t1", "t4"):
        a, b = G[p][1][f"def_{th}"], G[p][1][f"highs_{th}"]
        if st(a) == "optimal" and st(b) == "optimal" and obj(a) is not None and obj(b) is not None and not same(obj(a), obj(b)):
            bad.append(f"{p} {th}: 当方の最適値 {obj(a)} 対 HiGHS {obj(b)}")
        if {st(a), st(b)} == {"optimal", "infeasible"}: bad.append(f"{p} {th}: 最適と実行不能 (当方 {st(a)}、HiGHS {st(b)})")
print(f"\n食い違い (誤答) {len(bad)} 件")
for x in bad: print("  ", x)
