"""pset2 の集計: python analysis/pset2_20261205/summ.py [--base def] [--perprob] [res_s*.jsonl ...] → 標準出力
G 集合 (上限 300 秒) と見張りの集合 (上限 60 秒) を分けて、スレッドごとに、各腕を基準の腕 (--base、既定 def) と比べる
(analysis/lsboost_20261202/pdg/summ.py と analysis/rel240c_20261204/summ.py をもとにした)。上限は行の tl を使う。
- 解けた数 (基準 / 腕)。解けた = optimal か infeasible で、時間が上限以内。
- SGM 比: ずらし 10 秒の幾何平均の比 (腕 / 基準、1 より小さければ腕が速い)。解けない回は上限で数える。
  問題ごとに種の平均の log の比をとり、問題の間の平均と 95% 区間 (1.96 × 標準誤差)。
- 時間切れの問題 (基準・腕の両方が解けなかった回): 上限の時点の主ギャップ |z − z*| / max(|z|, |z*|)、双対ギャップ |b − z*| / max(|b|, |z*|)
  (解・下界なし、符号が逆なら 1、z* は solu.json の opt の値。実行不能の問題は外す)、
  PI (Berthold の primal integral: 主ギャップを [0, 上限] で積分して上限で割る。行の result.trace から作る) の平均と、腕の勝ち / 負け (差 1e-3 超)。
- 勝ち / 負け (回の単位): 両方解けたら時間、片方だけ解けたら解けた方、両方時間切れなら PI。() 内は 1.25 倍超の差だけ。符号検定の両側 p 値。
- 1.25 倍超の遅れ (問題ごとのずらした比) と、0.8 倍未満の速まりの問題の一覧。
- 食い違い: 既知の値 (solu.json) との不一致、同じ回の基準と腕の最適値の不一致・最適と実行不能の衝突。
- 揺れの大きい問題 (noisy.json、noise.py の規則。G 集合にも含まれうる): 各比べで、それらを除いた SGM 比 (区間つき) と、それらの問題ごとの比を別に出す。"""
import collections, glob, json, math, sys
from pathlib import Path
D = Path(__file__).resolve().parent
SH = 10.0
args = sys.argv[1:]
BASE = "def"
if "--base" in args:
    i = args.index("--base"); BASE = args[i + 1]; del args[i:i + 2]
PERPROB = "--perprob" in args
files = [x for x in args if x != "--perprob"] or [str(D / "res_s*.jsonl")]
RS = collections.defaultdict(dict)  # 集合 → {(問題, 設定, 種): 行} (同じ問題が G と見張りの両方にあっても分ける)
for f in files:
    for g in sorted(glob.glob(f)):
        for l in open(g, encoding="utf-8"):
            if l.strip():
                r = json.loads(l); RS[r.get("set")][(r["problem"], r["cfg"], r["seed"])] = r
R = {(k, st): r for st, d in RS.items() for k, r in d.items()}  # 全部の行 (頭の数え上げ用)
SOLU = json.loads((D / "solu.json").read_text())
NOISY = json.loads((D / "noisy.json").read_text())["problems"]
def st(r): return str(r["result"].get("status") or "").lower()
def TL(r): return float(r["tl"])
def solved(r): return st(r) in ("optimal", "infeasible") and (r["result"].get("time") or 1e9) <= TL(r) + 1e-6
def t(r): return min(r["result"].get("time") or TL(r), TL(r)) if solved(r) else TL(r)
def num(v): return v if isinstance(v, (int, float)) and math.isfinite(v) else None
def same(a, b): return abs(a - b) <= 1e-6 * max(1.0, abs(a), abs(b))
def ref(p):
    s = SOLU.get(p)
    return s["value"] if s and s.get("kind") == "opt" and isinstance(s.get("value"), (int, float)) else None
def gap(v, z):
    if v is None or z is None: return 1.0
    if abs(v - z) <= 1e-9 * max(1.0, abs(z)): return 0.0
    if v * z < 0: return 1.0
    return min(1.0, abs(v - z) / max(abs(v), abs(z)))
def pint(r, z):
    T = TL(r); tr = list(r["result"].get("trace") or [])
    fs, fo = num(r["result"].get("first_solution_time")), num(r["result"].get("first_solution_objective"))
    if fs is not None and fo is not None and (not tr or tr[0][0] > fs): tr = [[fs, fo]] + tr
    acc, last, g = 0.0, 0.0, 1.0
    for tt, v in tr:
        tt = min(tt, T); acc += g * (tt - last); last = tt; g = gap(v, z)
    return (acc + g * (T - last)) / T
def mean(v): return sum(v) / len(v) if v else float("nan")
def signp(w, l):
    n = w + l
    if n == 0: return 1.0
    return min(1.0, 2 * sum(math.comb(n, i) for i in range(min(w, l) + 1)) / 2 ** n)

bad_rows = [(p, c, s, st(r)) for ((p, c, s), _), r in R.items() if st(r) in ("", "crash", "error", "fetch_error", "killed")]
print(f"行 {len(R)}、crash・取得失敗・打ち切り {len(bad_rows)} {bad_rows[:10]}")
print(f"設定ごとの行の数: {dict(sorted(collections.Counter(c for (_, c, _), _ in R).items()))}")
print(f"ビルドのコミット: {dict(collections.Counter(r.get('commit') for r in R.values()))}")
print(f"機械: {dict(collections.Counter(r.get('cpu') for r in R.values()))}")
over = sorted(((r["result"].get("time") or 0) - TL(r), p, c, s) for ((p, c, s), _), r in R.items() if (r["result"].get("time") or 0) > TL(r) + 0.5)
print(f"上限を 0.5 秒より多く越えた回 {len(over)}: " + ", ".join(f"{p} {c} 種{s} +{d:.2f}s" for d, p, c, s in over[::-1][:8]) + "\n")


def ratio_ci(logs):
    n = len(logs); m = mean(logs)
    sd = (sum((x - m) ** 2 for x in logs) / (n - 1)) ** 0.5 if n > 1 else 0.0
    h = 1.96 * sd / n ** 0.5 if n else float("nan")
    return math.exp(m), math.exp(m - h), math.exp(m + h), n


def cmp(pset, A, B):
    """A = 腕、B = 基準 (同じスレッド)。"""
    R = RS[pset]
    keys = [(p, s) for (p, c, s), r in R.items() if c == A and (p, B, s) in R]
    if not keys: return None
    byp = collections.defaultdict(list)
    for p, s in keys: byp[p].append(s)
    logs, perprob, bad = [], {}, []
    na = nb = w = l = cw = cl = 0
    to = dict(pg=([], []), dg=([], []), pi=([], []), w=0, l=0, n=0)
    for p, ss in byp.items():
        lr = [math.log((t(R[(p, A, s)]) + SH) / (t(R[(p, B, s)]) + SH)) for s in ss]
        logs.append(mean(lr)); perprob[p] = math.exp(logs[-1])
        z = ref(p)
        for s in ss:
            a, b = R[(p, A, s)], R[(p, B, s)]
            na += solved(a); nb += solved(b)
            oa, ob = num(a["result"].get("objective")), num(b["result"].get("objective"))
            if st(a) == "optimal" and st(b) == "optimal" and oa is not None and ob is not None and not same(oa, ob): bad.append(f"{p} 種{s}: {oa} 対 {ob}")
            if {st(a), st(b)} == {"optimal", "infeasible"}: bad.append(f"{p} 種{s}: {st(a)} 対 {st(b)}")
            so = SOLU.get(p)
            for x in (a, b):
                ox = num(x["result"].get("objective"))
                if so and so["kind"] == "opt" and st(x) == "optimal" and ox is not None and not same(ox, so["value"]): bad.append(f"{p} {x['cfg']} 種{s}: {ox} 対 既知 {so['value']}")
                if so and so["kind"] == "inf" and st(x) == "optimal": bad.append(f"{p} {x['cfg']} 種{s}: optimal 対 既知 実行不能")
            if solved(a) and solved(b):
                q = (t(a) + SH) / (t(b) + SH); w += q < 1; l += q > 1; cw += q < 1 / 1.25; cl += q > 1.25
            elif solved(a) != solved(b):
                w += solved(a); l += solved(b); cw += solved(a); cl += solved(b)
            elif z is not None:
                x, y = pint(a, z), pint(b, z)
                to["n"] += 1
                to["pg"][0].append(gap(oa, z)); to["pg"][1].append(gap(ob, z))
                to["dg"][0].append(gap(num(a["result"].get("bound")), z)); to["dg"][1].append(gap(num(b["result"].get("bound")), z))
                to["pi"][0].append(x); to["pi"][1].append(y)
                if abs(x - y) > 1e-3:
                    w += x < y; l += x > y; cw += x * 1.25 < y; cl += y * 1.25 < x
                    to["w"] += x < y; to["l"] += x > y
    ratio, lo, hi, n = ratio_ci(logs)
    quiet = ratio_ci([math.log(perprob[p]) for p in perprob if p not in NOISY])
    sgm = lambda c: math.exp(mean([math.log(t(R[(p, c, s)]) + SH) for p, s in keys])) - SH
    return dict(nrun=len(keys), nprob=n, ratio=ratio, lo=lo, hi=hi, quiet=quiet, sa=sgm(A), sb=sgm(B), na=na, nb=nb, bad=bad,
                w=w, l=l, cw=cw, cl=cl, p=signp(w, l), to=to, perprob=perprob)


arms = sorted({c.rsplit("_t", 1)[0] for (_, c, _), _ in R})
for pset, lab in (("g", "G 集合"), ("guard", "見張りの集合")):
    tls = {TL(r) for r in RS[pset].values()}
    if not tls: continue
    print(f"#### {lab} (上限 {', '.join(f'{x:g}' for x in sorted(tls))} 秒)\n")
    for th in ("1", "4"):
        B = f"{BASE}_t{th}"
        rows = [(arm, cmp(pset, f"{arm}_t{th}", B)) for arm in arms if arm != BASE]
        rows = [(a, d) for a, d in rows if d]
        if not rows: continue
        print(f"== {th} スレッド (腕 / {BASE}、1 より小さければ腕が速い)\n")
        print(f"| 腕 | 回 (問題) | 解けた {BASE} → 腕 | SGM {BASE} → 腕 | SGM 比 | 95% 区間 | 勝ち / 負け (1.25 倍超) | 符号検定 p | "
              f"時間切れの回 | 主ギャップ {BASE} / 腕 | 双対ギャップ {BASE} / 腕 | PI {BASE} / 腕 | PI 勝ち / 負け | 食い違い |")
        print("|---|---|---|---|---:|---|---|---:|---:|---|---|---|---|---|")
        for arm, d in rows:
            to = d["to"]
            print(f"| {arm} | {d['nrun']} ({d['nprob']}) | {d['nb']} → {d['na']} | {d['sb']:.2f} → {d['sa']:.2f} | {d['ratio']:.3f} | [{d['lo']:.3f}, {d['hi']:.3f}] | "
                  f"{d['w']} / {d['l']} ({d['cw']} / {d['cl']}) | {d['p']:.3f} | {to['n']} | {mean(to['pg'][1]):.4f} / {mean(to['pg'][0]):.4f} | "
                  f"{mean(to['dg'][1]):.4f} / {mean(to['dg'][0]):.4f} | {mean(to['pi'][1]):.4f} / {mean(to['pi'][0]):.4f} | {to['w']} / {to['l']} | "
                  f"{'; '.join(d['bad']) or '0'} |")
        print()
        for arm, d in rows:
            pp = d["perprob"]
            harm = " ".join(f"{p} {pp[p]:.2f}" for p in sorted(pp, key=lambda q: -pp[q]) if pp[p] > 1.25) or "なし"
            good = " ".join(f"{p} {pp[p]:.2f}" for p in sorted(pp, key=pp.get) if pp[p] < 0.8) or "なし"
            print(f"- {arm}: 1.25 倍超の遅れ: {harm}")
            print(f"  0.8 倍未満の速まり: {good}")
            q = d["quiet"]; nz = {p: pp[p] for p in pp if p in NOISY}
            print(f"  揺れの大きい問題を除く ({q[3]} 問): SGM 比 {q[0]:.3f} [{q[1]:.3f}, {q[2]:.3f}]。揺れの大きい問題 ({len(nz)} 問) の比: "
                  + (" ".join(f"{p} {v:.2f}" for p, v in sorted(nz.items(), key=lambda kv: kv[1])) or "なし"))
            if PERPROB: print("  問題ごと: " + " ".join(f"{p} {pp[p]:.2f}" for p in sorted(pp, key=pp.get)))
        print()
