"""hnffull の集計 (analysis/candp_20261203/summ.py の写し。基準を前の既定 bounds_t1・bounds_t4 にした): python analysis/hnffull_20261208/summ.py [res_s*.jsonl ...] [--perprob] → 標準出力
(analysis/heurcont_20261202/s2/p/summ.py を元に、ずらしを 1 秒にし、時間の越え・時間切れの主ギャップと PI を足したもの)。
候補ごとに、同じスレッドの数の既定 (bounds_t1 か bounds_t4、前の既定 HNFPRE=bounds) と、両方そろった (問題, 種) で比べる:
- 比: ずらし幾何平均の比 (ずらし 1 秒、解けない回は上限 60 秒で数える)。問題ごとに種の平均の log をとり、問題の間の平均と
  95% 区間 (1.96 × 標準誤差)。1 より小さければ候補が速い。
- 解けた数 (既定 → 候補)、全種で 1.25 倍超の遅れ (素の時間の比か、ずらした比で、全種そろって 1.25 超) の問題と、そのノード数の比
  (ノードが同じくらいなら 1 ノードの手間、大きく違えば道筋の違いの見当)。
- 食い違い (誤答): 候補と既定の最適値の不一致・最適と実行不能の衝突、MIPLIB の既知の値 (solu.json) との不一致 (候補の回)。
- 時間の越え: 時間切れの回の (求解の時間 − 上限) の最大 (既定・候補)。
- 時間切れの問題: 両方が時間切れの回の主ギャップ (solu.json の既知の値に対する SCIP の定義) の平均と、
  主ギャップの積分 PI (暫定解の履歴 trace から、0〜60 秒、解がない間は 1) の平均 (既定 → 候補)。
- 目安: 区間の上端 <= 1.05、解けた数が減らない、全種 1.25 倍超の遅れなし、食い違い 0 を全部満たせば「候補」。
- `--perprob` を付けると、候補ごと・スレッド数ごとの問題単位の比 (種の比の幾何平均) の一覧も出す。"""
import collections, glob, json, math, sys
from pathlib import Path
D = Path(__file__).resolve().parent
sys.path.insert(0, str(D))
from cfg import CANDS  # noqa: E402
TL, SH = 60.0, 1.0
PERPROB = "--perprob" in sys.argv
files = [a for a in sys.argv[1:] if a != "--perprob"] or [str(D / "res_s*.jsonl")]
R = {}
for f in files:
    for g in glob.glob(f):
        for l in open(g, encoding="utf-8"):
            if l.strip():
                r = json.loads(l); R[(r["problem"], r["cfg"], r["seed"])] = r
SOLU = json.loads((D / "solu.json").read_text())
def st(r): return str(r["result"].get("status") or "").lower()
def solved(r): return st(r) in ("optimal", "infeasible")
def t(r): return min(r["result"].get("time") or TL, TL) if solved(r) else TL
def obj(r):
    v = r["result"].get("objective")
    return v if isinstance(v, (int, float)) and math.isfinite(v) else None
def same(a, b): return abs(a - b) <= 1e-6 * max(1.0, abs(a), abs(b))
def pgap(v, ref):
    """主ギャップ (SCIP/MIPLIB の定義): 解なし・符号が逆なら 1、それ以外は |v - ref| / max(|v|, |ref|)"""
    if v is None or ref is None: return 1.0
    if abs(v - ref) <= 1e-9 * max(1.0, abs(ref)): return 0.0
    if v * ref < 0: return 1.0
    return min(1.0, abs(v - ref) / max(abs(v), abs(ref)))
def pint(r, ref):
    """主ギャップの積分 (0〜TL 秒)。trace は [[秒, 値], ...] (最後の目的値と同じ向き)"""
    tr = r["result"].get("trace") or []
    acc, last_t, g = 0.0, 0.0, 1.0
    for tt, z in tr:
        tt = min(tt, TL); acc += g * (tt - last_t); last_t = tt; g = pgap(z, ref)
    return acc + g * (TL - last_t)
def ref(p):
    s = SOLU.get(p)
    return s["value"] if s and s.get("kind") in ("opt", "best") and isinstance(s.get("value"), (int, float)) else None


crash = [(p, c, s, st(r)) for (p, c, s), r in R.items() if st(r) in ("", "crash", "error", "fetch_error", "killed")]
print(f"行 {len(R)}、crash・取得失敗・打ち切り {len(crash)} {crash[:10]}")
print(f"設定ごとの行の数: {dict(sorted(collections.Counter(c for _, c, _ in R).items()))}")
cm = collections.Counter(r.get("commit") for r in R.values())
print(f"ビルドのコミット: {dict(cm)}\n")
rows = []
for name in CANDS:
    for th in ("t1", "t4"):
        base, proto = f"bounds_{th}", f"{name}_{th}"
        by = collections.defaultdict(list)
        for (p, c, s) in R:
            if c == proto and (p, base, s) in R: by[p].append(s)
        if not by:
            rows.append((name, th, None)); continue
        logs, slow, bad, nb, npr, perprob = [], [], [], 0, 0, {}
        over = [0.0, 0.0]; gaps = [[], []]; pis = [[], []]
        for p, ss in by.items():
            lr = [math.log((t(R[(p, proto, s)]) + SH) / (t(R[(p, base, s)]) + SH)) for s in ss]
            logs.append(sum(lr) / len(lr)); perprob[p] = math.exp(sum(lr) / len(lr))
            nb += sum(solved(R[(p, base, s)]) for s in ss); npr += sum(solved(R[(p, proto, s)]) for s in ss)
            raw = [t(R[(p, proto, s)]) / max(t(R[(p, base, s)]), 1e-9) for s in ss]
            if all(x > 1.25 for x in raw) or all(math.exp(x) > 1.25 for x in lr):
                nr = [(R[(p, proto, s)]["result"].get("nodes") or 0) / max(R[(p, base, s)]["result"].get("nodes") or 0, 1) for s in ss]
                slow.append(f"{p} {[round(x, 2) for x in raw]} (ノード比 {[round(x, 2) for x in nr]})")
            for s in ss:
                a, b = R[(p, proto, s)], R[(p, base, s)]
                if st(a) == "optimal" and st(b) == "optimal" and obj(a) is not None and obj(b) is not None and not same(obj(a), obj(b)):
                    bad.append(f"{p} 種 {s}: 最適値 {obj(a)} 対 既定 {obj(b)}")
                if {st(a), st(b)} == {"optimal", "infeasible"}:
                    bad.append(f"{p} 種 {s}: {st(a)} 対 既定 {st(b)}")
                sol = SOLU.get(p)
                if sol and sol["kind"] == "opt" and st(a) == "optimal" and obj(a) is not None and not same(obj(a), sol["value"]):
                    bad.append(f"{p} 種 {s}: 最適値 {obj(a)} 対 既知 {sol['value']}")
                if sol and sol["kind"] == "inf" and st(a) == "optimal":
                    bad.append(f"{p} 種 {s}: 最適 対 既知の実行不能")
                for i, x in enumerate((b, a)):
                    if st(x) == "time_limit":
                        over[i] = max(over[i], (x["result"].get("time") or TL) - TL)
                if st(a) == "time_limit" and st(b) == "time_limit" and ref(p) is not None:
                    for i, x in enumerate((b, a)):
                        gaps[i].append(pgap(obj(x), ref(p))); pis[i].append(pint(x, ref(p)))
        n = len(logs); m = sum(logs) / n
        sd = (sum((x - m) ** 2 for x in logs) / (n - 1)) ** 0.5 if n > 1 else 0.0
        h = 1.96 * sd / n ** 0.5
        mean = lambda v: sum(v) / len(v) if v else float("nan")  # noqa: E731
        rows.append((name, th, dict(n=n, ratio=math.exp(m), lo=math.exp(m - h), hi=math.exp(m + h), nb=nb, npr=npr, slow=slow, bad=bad,
                                    nrun=sum(len(v) for v in by.values()), perprob=perprob, over=over, ntl=len(gaps[0]),
                                    gap=(mean(gaps[0]), mean(gaps[1])), pi=(mean(pis[0]), mean(pis[1])),
                                    good=sorted((p for p, x in perprob.items() if x < 0.8), key=lambda p: perprob[p]),
                                    harm=sorted((p for p, x in perprob.items() if x > 1.25), key=lambda p: -perprob[p]))))


def plist(d, key):
    pp = d["perprob"]
    return f"{len(d[key])}: " + (" ".join(p + " " + format(pp[p], ".2f") for p in d[key]) or "—")


for th in ("t1", "t4"):
    print(f"== {'1' if th == 't1' else '4'} スレッド (既定 bounds_{th} との比、ずらし 1 秒。1 より小さければ候補が速い)\n")
    print("| 候補 | 回 | 比 | 95% 区間 | 解けた数 既定 → 候補 | 全種 1.25 倍超の遅れ | 食い違い | 越えの最大 (秒) 既定 / 候補 | 時間切れ (両方) の数・主ギャップ・PI 既定 → 候補 | 目安 | 効いた (< 0.8) | 害 (> 1.25) |")
    print("|---|---:|---:|---|---|---|---|---|---|---|---|---|")
    for name, t_, d in rows:
        if t_ != th: continue
        if d is None:
            print(f"| {name} | 0 | — | — | — | — | — | — | — | 結果なし | — | — |"); continue
        ok = d["hi"] <= 1.05 and d["npr"] >= d["nb"] and not d["slow"] and not d["bad"]
        why = [w for w, c in (("区間上端", d["hi"] > 1.05), ("解けた数", d["npr"] < d["nb"]), ("遅れ", bool(d["slow"])), ("食い違い", bool(d["bad"]))) if c]
        print(f"| {name} | {d['nrun']} | {d['ratio']:.3f} | [{d['lo']:.3f}, {d['hi']:.3f}] | {d['nb']} → {d['npr']} | {'; '.join(d['slow']) or 'なし'} | "
              f"{'; '.join(d['bad']) or '0'} | {d['over'][0]:.2f} / {d['over'][1]:.2f} | "
              f"{d['ntl']}・{d['gap'][0]:.4f} → {d['gap'][1]:.4f}・{d['pi'][0]:.2f} → {d['pi'][1]:.2f} | "
              f"{'候補' if ok else '外れ (' + '・'.join(why) + ')'} | {plist(d, 'good')} | {plist(d, 'harm')} |")
    print()
if PERPROB:
    print("== 問題単位の比 (種の比の幾何平均、ずらし 1 秒。1 より小さければ候補が速い)\n")
    for name, th, d in rows:
        if d is None: continue
        pp = d["perprob"]
        print(f"{name}_{th}: " + " ".join(f"{p} {pp[p]:.2f}" for p in sorted(pp, key=lambda q: pp[q])))
