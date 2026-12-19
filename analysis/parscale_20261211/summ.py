"""PARSCALE の集計: python analysis/parscale_20261211/summ.py [結果...] → Markdown を標準出力へ
同じ (問題, 種) の 1T と 4T の組ごとに、4T の実時間が理想 (1T の 1/4) からどれだけ延びたかを 4 つの元に分ける。

記号 (TREEPAR の行から。4T の「スレッドごとの行」の時刻は従を始めた時刻からの秒):
- T1・T4: 全体の秒、s1・s4: 木の始まり (TREEPAR の tree start)、N1・N4: ノード数 (4T は全スレッドの和)、k: 木のスレッドの数 (4)
- 木の時間 R1 = T1 − s1、R4 = T4 − s4
- 4T の木のスレッド t の働いた秒 b_t = end_t − first_t − idle_t − tail_t (lns は働いた側に入れる。1T の木の秒も LNS を含むので合わせる)
- 待ちの秒 = first_t (最初のノードまで) + idle_t (溜め場が空で待った) + tail_t (最後の待ち) + (R4 − (workers start − s4) − end_t の残り)
- ノード 1 個の秒: τ1 = R1 / N1、τ4 = Σ b_t / N4
- 稼働率 u = Σ b_t / (k R4)
恒等式 (定義からそのまま成り立つ): R4 / (R1 / k) = (N4 / N1) × (τ4 / τ1) ÷ u
- ③ 重複 = N4 / N1、② ノードの遅れ = τ4 / τ1、④ 待ち = 1 / u
- ① 1 本で進む部分: 4T の延び T4 / (T1 / k) のうち、根の側 (s4 − s1 / k) が占める分。木の側 (R4 − R1 / k) を ②③④ の log の比で分ける
- ③ は両方解けた組だけで意味がある (時間切れの組は、ノードの速さ (N/R) の比だけを出す)"""
import glob, json, math, re, sys
from collections import defaultdict
from pathlib import Path
D = Path(__file__).resolve().parent
files = sys.argv[1:] or sorted(glob.glob(str(D / "res_s*.jsonl")))
R = {}
for f in files:
    for l in open(f, encoding="utf-8"):
        if l.strip():
            r = json.loads(l)
            R[(r["problem"], r["set"], r["cfg"], r["seed"])] = r
num = r"([-0-9.eE+]+)"


def parse(r):
    """TREEPAR・LCGTHREAD の行から数を取り出す。取れなければ None"""
    L = r["result"].get("lcg", {}).get("lines", [])
    tot = [l for l in L if l.startswith("TREEPAR: total")]
    if not tot:
        return None
    m = re.search(rf"total {num}s tree start {num}s workers start {num}s threads (\d+)", tot[-1])
    # TREEPAR の秒は前処理の後 (求解器を作ったとき) から数える。前処理の秒 (結果の秒 − TREEPAR の全体) を根の側に足す
    T = float(r["result"].get("time") or 0.0)
    pre = max(0.0, T - float(m[1]))
    o = {"T": T, "s": pre + float(m[2]), "w": float(m[3]), "k": int(m[4]), "th": [], "pre": pre}
    nd = [l for l in L if "MIP: node diag:" in l]
    if nd:
        m2 = re.search(rf"node LPs (\d+) .*? iters (\d+) .*? LP secs {num}", nd[-1])
        if m2:
            o["lp"] = (int(m2[1]), int(m2[2]), float(m2[3]))
    for l in L:
        if l.startswith("TREEPAR: balance"):
            m = re.search(rf"tid (\d+) ready {num}s first {num}s end {num}s idle {num}s .*? lns {num}s tail {num}s sync {num}s nodes (\d+)", l)
            if m:
                o["th"].append({"tid": int(m[1]), "first": float(m[3]), "end": float(m[4]), "idle": float(m[5]), "lns": float(m[6]), "tail": float(m[7]), "sync": float(m[8]), "nodes": int(m[9])})
    lc = [l for l in L if l.startswith("LCGTHREAD: {")]
    if lc:
        try:
            j = json.loads(lc[-1][len("LCGTHREAD: "):])
            o["lcg"] = j
        except Exception:  # noqa: BLE001 (4000 文字で切れた行)
            m = re.search(rf'"lcg_secs": {num}.*?"closed_at": (null|{num})', lc[-1])
            o["lcg"] = {"lcg_secs": float(m[1]), "closed_at": None if m[2] == "null" else float(m[2])} if m else {}
    return o


def solved(r):
    return r["result"]["status"] in ("optimal", "infeasible")


def gm(v):
    v = [x for x in v if x and x > 0 and math.isfinite(x)]
    return math.exp(sum(math.log(x) for x in v) / len(v)) if v else float("nan")


pairs = []
for (p, s, cfg, seed), r1 in R.items():
    if cfg != "def_t1":
        continue
    r4 = R.get((p, s, "def_t4", seed))
    if not r4:
        continue
    a, b = parse(r1), parse(r4)
    pairs.append((p, s, seed, r1, r4, a, b))
print("# PARSCALE: 1T → 4T の伸びを削る元の内訳\n")
print(f"- 結果のファイル: {', '.join(Path(f).name for f in files)}")
print(f"- 回: {len(R)}、1T・4T がそろった組: {len(pairs)}")
cm = defaultdict(int); cpu = defaultdict(int)
for r in R.values():
    cm[r.get("commit")] += 1; cpu[r.get("cpu")] += 1
print("- 版 (commit 欄): " + "、".join(f"{c} {n}" for c, n in cm.items()))
print("- 台: " + "、".join(f"{c} {n}" for c, n in cpu.items()))
crash = [k for k, r in R.items() if r["result"]["status"] not in ("optimal", "infeasible", "time_limit")]
bad = []
for p, s, seed, r1, r4, a, b in pairs:
    x, y = r1["result"], r4["result"]
    if x["status"] == y["status"] == "optimal" and abs(x["objective"] - y["objective"]) > 1e-6 * max(1, abs(x["objective"])):
        bad.append((p, seed, x["objective"], y["objective"]))
    if {x["status"], y["status"]} == {"optimal", "infeasible"}:
        bad.append((p, seed, x["status"], y["status"]))
print(f"- crash・killed: {len(crash)} {crash[:5]}、1T と 4T の答えの食い違い: {len(bad)} {bad[:5]}")
nop = [(p, seed) for p, s, seed, r1, r4, a, b in pairs if not a or not b or not b["th"]]
print(f"- TREEPAR の行が取れなかった組: {len(nop)} {nop[:8]}\n")

rows = []
for p, s, seed, r1, r4, a, b in pairs:
    if not a or not b or not b["th"]:
        continue
    T1, T4 = a["T"], b["T"]
    s1, s4 = min(a["s"], T1), min(b["s"], T4)
    R1, R4 = T1 - s1, T4 - s4
    N1, N4 = r1["result"].get("nodes") or 0, r4["result"].get("nodes") or 0
    k = b["k"]
    busy = sum(max(0.0, t["end"] - t["first"] - t["idle"] - t["tail"]) for t in b["th"])
    first = sum(t["first"] for t in b["th"]); idle = sum(t["idle"] for t in b["th"]); tail = sum(t["tail"] for t in b["th"])
    u = busy / (k * R4) if R4 > 0 else float("nan")
    t1 = R1 / N1 if N1 else float("nan"); t4 = busy / N4 if N4 else float("nan")
    lcg = b.get("lcg", {})
    if T1 <= 0 or T4 <= 0:
        continue
    lpt = lambda o: (o["lp"][2] / o["lp"][1]) if o.get("lp") and o["lp"][1] > 0 and o["lp"][2] > 0 else None
    hw = (lpt(b) / lpt(a)) if lpt(a) and lpt(b) else None
    rows.append(dict(hw=hw, pre1=a["pre"], pre4=b["pre"], p=p, set=s, seed=seed, both=solved(r1) and solved(r4), s1st=solved(r1), s4st=solved(r4), T1=T1, T4=T4, s1=s1, s4=s4, R1=R1, R4=R4, N1=N1, N4=N4, k=k,
                     busy=busy, first=first, idle=idle, tail=tail, u=u, tau1=t1, tau4=t4, lcg_secs=lcg.get("lcg_secs"), closed=lcg.get("closed_at"),
                     nth=len(b["th"]), tn=[t["nodes"] for t in b["th"]]))


ROOTR = []


def decomp(rs, label):
    """伸びの分解 (幾何平均)。rs は両方解けた組"""
    rs = [x for x in rs if x["R1"] > 0.05 and x["R4"] > 0 and x["N1"] > 0 and x["N4"] > 0 and x["u"] > 0]
    if not rs:
        return
    S = gm([x["T1"] / x["T4"] for x in rs])
    ideal = gm([x["T4"] / (x["T1"] / x["k"]) for x in rs])
    hw = gm([x["hw"] for x in rs if x["hw"]])
    dup = gm([x["N4"] / x["N1"] for x in rs]); slow = gm([x["tau4"] / x["tau1"] for x in rs]); wait = gm([1 / x["u"] for x in rs])
    tree = gm([x["R4"] / (x["R1"] / x["k"]) for x in rs])
    fs1 = gm([x["s1"] / x["T1"] for x in rs if x["s1"] > 0]); fs4 = gm([x["s4"] / x["T4"] for x in rs if x["s4"] > 0])
    ROOTR.append((label, gm([x["s4"] / x["s1"] for x in rs if x["s1"] > 0 and x["s4"] > 0]), gm([x["pre4"] / x["pre1"] for x in rs if x["pre1"] > 0.01 and x["pre4"] > 0])))
    # 延び T4 − T1/k の内訳 (秒の和で)
    ex_root = sum(x["s4"] - x["s1"] / x["k"] for x in rs); ex_tree = sum(x["R4"] - x["R1"] / x["k"] for x in rs)
    # 木の延びを log の比で ②③④ に分ける (組ごとに秒を配る)
    part = defaultdict(float)
    for x in rs:
        e = x["R4"] - x["R1"] / x["k"]
        lg = {"dup": math.log(x["N4"] / x["N1"]), "slow": math.log(x["tau4"] / x["tau1"]), "wait": math.log(1 / x["u"])}
        tot = sum(lg.values())
        if abs(tot) < 1e-12:
            continue
        for kk, v in lg.items():
            part[kk] += e * v / tot
    ex = ex_root + ex_tree
    print(f"| {label} | {len(rs)} | {S:.3f} | {ideal:.2f} | {fs1:.3f} / {fs4:.3f} | {tree:.2f} | {dup:.2f} | {slow:.2f} ({hw:.2f}) | {wait:.2f} | "
          f"{100 * ex_root / ex:.0f}% | {100 * part['dup'] / ex:.0f}% | {100 * part['slow'] / ex:.0f}% | {100 * part['wait'] / ex:.0f}% |")


print("## 1. 両方解けた組の分解 (幾何平均)\n")
print("- 伸び = T1 / T4。延び = T4 / (T1 / 4) (理想なら 1)。根の割合 = 木の始まり / 全体 (1T / 4T)。")
print("- 木の延び = R4 / (R1 / 4) = ③ 重複 × ② ノードの遅れ × ④ 待ち (定義から恒等)。")
print("- ② の括弧は、主のスレッドの木の LP の反復 1 回あたりの秒の 4T / 1T (メモリ・キャッシュの取り合いなど、仕事の量によらない遅れの目安)。")
print("- 注意: 1T の木の秒には、1T の LCG の取り分・木の中の解探しも入る。4T の木のスレッドの働いた秒には LCG の専用スレッドの分は入らないので、② は 1 より小さく出やすい。")
print("- 右の 4 列は、延びた秒 (Σ (T4 − T1 / 4)) の内訳。木の延びは組ごとに ②③④ の log の比で配った。負は「その元が逆に効いた」 (重複が 1 未満など)。\n")
print("| 群 | 組 | 伸び | 延び | 根の割合 1T / 4T | 木の延び | ③ 重複 | ② ノードの遅れ (LP 反復 1 回の秒の比) | ④ 待ち (1/稼働率) | ① 根 | ③ | ② | ④ |")
print("|---|---|---|---|---|---|---|---|---|---|---|---|---|")
both = [x for x in rows if x["both"]]
decomp(both, "全部")
decomp([x for x in both if x["set"] == "p58"], "P58 60 秒")
decomp([x for x in both if x["set"] == "lcgproof"], "lcgproof 300 秒")
decomp([x for x in both if x["T1"] >= 10], "1T で 10 秒以上")
decomp([x for x in both if x["T1"] < 10], "1T で 10 秒未満")
print()
print("- 根の側の秒 (前処理 + 根) の 4T / 1T (幾何平均): " + "、".join(f"{l} {a:.2f} (前処理だけ {b:.2f})" for l, a, b in ROOTR))
print()
print("## 2. 時間切れを含む組の、木のノードの速さ (幾何平均)\n")
print("- ノードの速さの比 = (N4 / R4) / (N1 / R1) = k × 稼働率 ÷ ② (理想なら 4)。\n")
print("| 群 | 組 | ノードの速さの比 | ② ノードの遅れ | ④ 待ち (1/稼働率) |")
print("|---|---|---|---|---|")
for lab, rs in [("両方時間切れ", [x for x in rows if not x["s1st"] and not x["s4st"]]), ("片方だけ解けた", [x for x in rows if x["s1st"] != x["s4st"]]), ("全部", rows)]:
    rs = [x for x in rs if x["R1"] > 0.05 and x["R4"] > 0 and x["N1"] > 0 and x["N4"] > 0 and x["u"] > 0]
    if rs:
        print(f"| {lab} | {len(rs)} | {gm([(x['N4'] / x['R4']) / (x['N1'] / x['R1']) for x in rs]):.2f} | {gm([x['tau4'] / x['tau1'] for x in rs]):.2f} | {gm([1 / x['u'] for x in rs]):.2f} |")
print()
print("## 3. 待ちの内訳 (4T、全部の組の和、木の秒 k × R4 に対する割合)\n")
kr = sum(x["k"] * x["R4"] for x in rows)
print(f"- 働いた {100 * sum(x['busy'] for x in rows) / kr:.1f}%、最初のノードまで {100 * sum(x['first'] for x in rows) / kr:.1f}%、"
      f"溜め場が空で待った {100 * sum(x['idle'] for x in rows) / kr:.1f}%、最後の待ち {100 * sum(x['tail'] for x in rows) / kr:.1f}%、"
      f"残り (従を始めるまでなど) {100 * (kr - sum(x['busy'] + x['first'] + x['idle'] + x['tail'] for x in rows)) / kr:.1f}%")
lc = [x for x in rows if x["lcg_secs"] is not None]
print(f"- LCG の専用スレッド: 4T の {len(lc)} 回で、LCG の秒 / 全体の秒の幾何平均 {gm([x['lcg_secs'] / x['T4'] for x in lc if x['lcg_secs']]):.2f}、"
      f"閉じた回 {sum(1 for x in lc if x['closed'] is not None)}")
print()
print("## 4. 組ごと (両方解けた組、延びの大きい順)\n")
print("| 問題 | 組 | 種 | T1 | T4 | 伸び | 根 s1 / s4 (前処理 1T / 4T) | N1 | N4 (スレッドごと) | ③ | ② | ④ | LCG 秒 |")
print("|---|---|---|---|---|---|---|---|---|---|---|---|---|")
for x in sorted(both, key=lambda x: -(x["T4"] / (x["T1"] / x["k"]))):
    print(f"| {x['p']} | {x['set']} | {x['seed']} | {x['T1']:.1f} | {x['T4']:.1f} | {x['T1'] / x['T4']:.2f} | {x['s1']:.1f} / {x['s4']:.1f} ({x['pre1']:.1f} / {x['pre4']:.1f}) | {x['N1']} | {x['N4']} ({'/'.join(map(str, x['tn']))}) | "
          f"{x['N4'] / x['N1'] if x['N1'] else float('nan'):.2f} | {x['tau4'] / x['tau1'] if x['tau1'] and x['tau1'] == x['tau1'] else float('nan'):.2f} | {1 / x['u'] if x['u'] > 0 else float('nan'):.2f} | {x['lcg_secs'] if x['lcg_secs'] is not None else '-'} |")
