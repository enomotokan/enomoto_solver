"""集計: python summ.py [--perprob] → 標準出力。
res.jsonl の 1 スレッドの 3 つ (ours・exact_lp・exact_nolp) がそろった問題で、当方と Exact の各設定を比べる。
参考に、cpsat_20261202 の同じ問題の当方・CP-SAT の 1・4 スレッドの行 (別の台・別の時刻の計測) を並べる。
指標は cpsat_20261202/summ.py と同じ (どれも閾値を置かない連続の量):
- 主ギャップ: |z − z*| / max(|z|, |z*|)、解なし・符号が逆なら 1。基準値 z* は cpsat と同じ solu.json。
- primal integral (PI): 主ギャップを 0〜60 秒で積分して 60 で割ったもの。解が出るまでは 1。
- 最初の解の時刻: shifted geometric mean (ずらし 1 秒、解なしは 60)。
- 勝ち負け: 同じ問題で差の符号 (差 1e-9 以下は引き分け)。
- 最適性の証明: optimal の回の数。括弧は食い違い (optimal なのに既知の最適値と合わない、または実行可能な問題を infeasible と返した)。
- Exact の解は元の問題で確かめた破れ (viol) を見る。viol > 1e-6 の回は主ギャップ 1 (解なし) とする。
- 当方の履歴 (`MIP-INC`) の最後の値が最後の目的値と合わない回は、PI・最初の解の比べから外す (cpsat と同じ。その問題は全部の設定で外す)。"""
import collections, glob, json, math, sys
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
C = WT / "analysis/cpsat_20261202"
PERPROB = "--perprob" in sys.argv
SOLU = json.loads((WT / "analysis/combo2_20261125/s2/solu.json").read_text())
SOLU.update({k: v for k, v in json.loads((WT / "analysis/bighighs_20261201/c/pw/solu.json").read_text()).items() if k not in SOLU})
KIND = json.loads((C / "kinds.json").read_text())
VIOL = 1e-6
TL = 60.0

R = {}
for l in open(D / "res.jsonl", encoding="utf-8"):
    if l.strip():
        r = json.loads(l); R[(r["problem"], r["solver"])] = r
REF = {}
for f in sorted(glob.glob(str(C / "res_s*.jsonl"))) + [str(C / "res_fix.jsonl"), str(C / "res_retrace.jsonl")]:
    if Path(f).exists():
        for l in open(f, encoding="utf-8"):
            if l.strip():
                r = json.loads(l); REF[(r["problem"], f"{r['solver']}{r['threads']}t")] = r


def pgap(z, ref):
    if z is None or ref is None or not isinstance(z, (int, float)) or not math.isfinite(z):
        return 1.0
    if abs(z - ref) <= 1e-9 * max(1.0, abs(ref)):
        return 0.0
    if z * ref < 0:
        return 1.0
    return min(1.0, abs(z - ref) / max(abs(z), abs(ref)))


def usable(r):
    v = r["result"].get("viol")
    return not (v is not None and v > VIOL)


def integral(r, ref):
    tr = [(min(t, TL), z) for t, z in (r["result"].get("trace") or [])] if usable(r) else []
    acc, tp, gp = 0.0, 0.0, 1.0
    for t, z in tr:
        acc += gp * (t - tp); tp, gp = t, pgap(z, ref)
    return (acc + gp * (TL - tp)) / TL


def final(r, ref):
    if not usable(r):
        return 1.0
    z = r["result"].get("objective")
    if not isinstance(z, (int, float)):
        tr = r["result"].get("trace") or []
        z = tr[-1][1] if tr else None
    return pgap(z, ref)


def first(r):
    t = r["result"].get("first_solution_time")
    return min(t, TL) if isinstance(t, (int, float)) and math.isfinite(t) and usable(r) else TL


def proved(r):
    return str(r["result"].get("status") or "") == "optimal"


def wrong(r, ref, sol):
    if str(r["result"].get("status") or "") == "infeasible":
        return True
    return proved(r) and sol["kind"] == "opt" and (not usable(r) or final(r, ref) > VIOL)


def trace_ok(r):
    res = r["result"]; tr = res.get("trace") or []; z = res.get("objective")
    if not tr:
        return not isinstance(z, (int, float))
    return isinstance(z, (int, float)) and abs(z - tr[-1][1]) <= 1e-6 * max(1.0, abs(z))


def group(p):
    k = KIND.get(p, {})
    return k.get("kind", "?"), ("sppc" if k.get("sppc", 0) > 0.5 else "other")


def sgm(xs, sh=1.0):
    return math.exp(sum(math.log(x + sh) for x in xs) / len(xs)) - sh if xs else float("nan")


S = ["ours", "exact_lp", "exact_nolp"]
SREF = ["ours1t", "cpsat1t", "ours4t", "cpsat4t"]
probs = sorted({p for p, s in R if all((p, x) in R for x in S)})
rows = []; bad = []
for p in probs:
    sol = SOLU.get(p)
    if not sol or sol["kind"] == "inf":
        continue
    ref = sol["value"]
    x = dict(p=p, g=group(p), ref=ref)
    tok = trace_ok(R[(p, "ours")])
    for s in S + SREF:
        r = R.get((p, s)) if s in S else REF.get((p, s))
        if r is None:
            x[s] = None; continue
        if s in ("ours1t", "ours4t"):
            tok = tok and trace_ok(r)
        st = str(r["result"].get("status") or "")
        if st.startswith("error") or st in ("crash", "unknown") and r["result"].get("tail"):
            bad.append((p, s, st))
        x[s] = dict(i=integral(r, ref), f=final(r, ref), t=first(r), pr=proved(r), w=wrong(r, ref, sol), z=r["result"].get("objective"),
                    st=st, viol=r["result"].get("viol"), stats=r["result"].get("stats", {}))
    x["tok"] = tok
    rows.append(x)
print(f"問題 {len(rows)} (3 設定がそろった問題 {len(probs)})、失敗 {len(bad)} {bad[:10]}")
nv = collections.Counter(s for x in rows for s in S if x[s] and x[s]["viol"] is not None and x[s]["viol"] > VIOL)
print(f"解の破れ > {VIOL:g}: {dict(nv)}")


def line(name, L, cols):
    n = len(L)
    if not n:
        return
    T = [x for x in L if x["tok"]]
    out = [name, str(n), str(len(T))]
    for s in cols:
        A = [x[s] for x in L if x[s]]; AT = [x[s] for x in T if x[s]]
        if not A:
            out.append("—"); continue
        out.append(f"{sum(a['i'] for a in AT) / max(1, len(AT)):.3f} / {sum(a['f'] for a in A) / len(A):.3f} / "
                   f"{sum(1 for a in A if a['f'] == 0.0)} / {sum(1 for a in A if a['f'] < 1.0)} / {sgm([a['t'] for a in AT]):.2f} / "
                   f"{sum(a['pr'] for a in A)} ({sum(a['w'] for a in A)})")
    print("| " + " | ".join(out) + " |")


def wl(name, L, a, b):
    """b が a に勝った / 負けた数 (PI は履歴の使える問題、主ギャップは全部)"""
    T = [x for x in L if x["tok"] and x[a] and x[b]]; A = [x for x in L if x[a] and x[b]]
    wi = sum(1 for x in T if x[b]["i"] < x[a]["i"] - 1e-9); li = sum(1 for x in T if x[b]["i"] > x[a]["i"] + 1e-9)
    wf = sum(1 for x in A if x[b]["f"] < x[a]["f"] - 1e-9); lf = sum(1 for x in A if x[b]["f"] > x[a]["f"] + 1e-9)
    return f"{wi} / {li} | {wf} / {lf}"


GROUPS = [("整数だけ (bin+int)", lambda x: True), ("bin", lambda x: x["g"][0] == "bin"), ("bin・sppc", lambda x: x["g"] == ("bin", "sppc")),
          ("bin・other", lambda x: x["g"] == ("bin", "other")), ("int", lambda x: x["g"][0] == "int"),
          ("int・sppc", lambda x: x["g"] == ("int", "sppc")), ("int・other", lambda x: x["g"] == ("int", "other"))]
print("\n== 1 スレッド (この計測、同じ台)。各欄は PI / 主ギャップ / 既知の値に届いた / 解あり / 最初の解 SGM 秒 / 証明 (食い違い)\n")
print("| 型 | 問題 | PI の問題 | 当方 | Exact LP あり | Exact LP なし |")
print("|---|---:|---:|---|---|---|")
for name, f in GROUPS:
    line(name, [x for x in rows if f(x)], S)
print("\n勝ち負け (左の設定に対して右が勝ち / 負け。PI | 主ギャップ)\n")
print("| 型 | LP あり 対 当方: PI | 主ギャップ | LP なし 対 当方: PI | 主ギャップ | LP あり 対 LP なし: PI | 主ギャップ |")
print("|---|---|---|---|---|---|---|")
for name, f in GROUPS:
    L = [x for x in rows if f(x)]
    if L:
        print(f"| {name} | {wl(name, L, 'ours', 'exact_lp')} | {wl(name, L, 'ours', 'exact_nolp')} | {wl(name, L, 'exact_nolp', 'exact_lp')} |")
print("\n== 参考: cpsat_20261202 の同じ問題の行 (別の台・別の時刻。当方 1T はこの計測の当方 1T との揺れの目安にもなる)\n")
print("| 型 | 問題 | PI の問題 | 当方 1T (cpsat) | CP-SAT 1T | 当方 4T | CP-SAT 4T |")
print("|---|---:|---:|---|---|---|---|")
for name, f in GROUPS[:1] + GROUPS[1:2] + GROUPS[4:5]:
    line(name, [x for x in rows if f(x)], SREF)
print("\nExact LP あり 対 CP-SAT 4T・当方 4T (PI | 主ギャップ の勝ち / 負け、左に対して右)\n")
for name, f in GROUPS[:1] + GROUPS[1:2] + GROUPS[4:5]:
    L = [x for x in rows if f(x)]
    print(f"  {name}: CP-SAT 4T 対 Exact LP あり {wl(name, L, 'exact_lp', 'cpsat4t')}、当方 4T 対 Exact LP あり {wl(name, L, 'exact_lp', 'ours4t')}")
W = [(x["p"], s, x[s]["st"], x[s]["z"], x["ref"]) for x in rows for s in S if x[s] and x[s]["w"]]
print(f"\n証明の食い違い ({len(W)} 回): {W}")
B = [x["p"] for x in rows if not x["tok"]]
print(f"\n当方の履歴が合わず PI・最初の解から外した問題 ({len(B)}): {' '.join(B)}")
st = collections.defaultdict(list)
for x in rows:
    for s in ("exact_lp", "exact_nolp"):
        if x[s]:
            st[s].append(x[s]["stats"])
for s, L in st.items():
    def med(k):
        v = sorted(d.get(k, 0.0) for d in L); return v[len(v) // 2] if v else 0
    print(f"{s}: 衝突数の中央値 {med('conflicts'):.0f}、再スタート {med('restarts'):.0f}、LP 呼び出し {med('LP calls'):.0f}、LP 時間 {med('LP total time'):.2f} 秒、"
          f"Farkas 制約 {med('LP Farkas constraints'):.0f}、双対の制約 {med('LP dual constraints'):.0f}")
if PERPROB:
    print("\n問題ごと (PI 当方 / LP あり / LP なし / CP-SAT 4T、主ギャップ 同じ順、状態)。LP あり − 当方 の PI の差の小さい順:")
    for x in sorted(rows, key=lambda x: (x["exact_lp"]["i"] - x["ours"]["i"])):
        def g(s, k):
            return f"{x[s][k]:.3f}" if x[s] else "—"
        print(f"  {x['p']} [{x['g'][0]},{x['g'][1]}]{'' if x['tok'] else ' (履歴外し)'} PI {g('ours','i')} / {g('exact_lp','i')} / {g('exact_nolp','i')} / {g('cpsat4t','i')}"
              f"  gap {g('ours','f')} / {g('exact_lp','f')} / {g('exact_nolp','f')} / {g('cpsat4t','f')}  "
              f"{x['ours']['st']} / {x['exact_lp']['st']} / {x['exact_nolp']['st']}")
