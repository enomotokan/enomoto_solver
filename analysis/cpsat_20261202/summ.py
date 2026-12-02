"""集計: python summ.py [res_s*.jsonl ...] [--perprob] → 標準出力。
同じ (問題, スレッド, 種) で当方 (ours) と CP-SAT (cpsat) の両方がそろった組で比べる。基準値は solu.json (MIPLIB の既知の最適値・最良値、
analysis/combo2_20261125/s2/solu.json と P の solu.json を合わせたもの)。実行不能が既知の問題は外す。
指標 (どれも閾値を置かない連続の量):
- 主ギャップ (制限時間の時点の暫定解): |z − z*| / max(|z|, |z*|)、解なし・符号が逆なら 1 (SCIP・MIPLIB の定義)。
- primal integral: 主ギャップを時刻の関数として 0〜上限で積分し、上限で割ったもの (0〜1、小さいほど良い。Berthold 2013)。
  暫定解の履歴 (trace) から作る。解が出るまでは 1。
- 最初の解の時刻 (解なしは上限)。
- 勝ち負け: 主ギャップの差・primal integral の差の符号。両方とも差が 1e-9 以下なら引き分け。
- 型ごと (kinds.json の kind と、sppc (全係数 1 の 0-1 行の割合) が半分を超えるか) に、平均の primal integral・平均の主ギャップ・勝ち負けを出す。
CP-SAT の解は元の問題で確かめた破れ (viol) を見る。viol > 1e-6 の回は「破れ」として数え、主ギャップ 1 (解なし) とする。
- 最適性の証明: 状態が optimal の回の数。CP-SAT は連続変数を整数に倍率をかけて置き換え、小数の係数も近似して解くので、
  連続変数を含む問題 (mixed) の optimal は元の問題の最適性の証明にならない。そこで「証明が既知の最適値と食い違う」回
  (解が破れ (viol > 1e-6) か、主ギャップが 1e-6 を超える。1e-6 は破れの判定と同じ許容) も数え、括弧で添え、一覧も出す。
  既知の値が最良値 (kind best) の問題は食い違いを数えない。実行不能が既知の問題は外してあるので、状態 infeasible の回
  (CP-SAT が読み込み直後に実行不能と返す回がある) も誤った証明として食い違いに数える (証明の数には入れない)。
- 当方の暫定解の履歴 (`MIP-INC`) は、問題を成分に分けて解く経路 (COMPSPLIT) では成分ごとの目的値を記録してしまい、
  また最後の改善が記録に入らない経路もある。履歴の最後の値が最後の目的値と合わない (相対 1e-6 を超えて違う) 回は
  履歴を信用できないので、その組 (両ソルバー) を primal integral と最初の解の時刻の比べから外す (主ギャップ・証明には残す)。
  外した組の数は表の「PI の組」の列に出し、問題の一覧も出す。"""
import collections, glob, json, math, sys
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
PERPROB = "--perprob" in sys.argv
# res_fix.jsonl (refix.py が取り直した CP-SAT の回)・res_retrace.jsonl (retrace.py が直した履歴で取り直した当方の回) は後に読み、同じ組を置き換える
files = [a for a in sys.argv[1:] if not a.startswith("--")] or [str(D / "res_s*.jsonl"), str(D / "res_fix.jsonl"), str(D / "res_retrace.jsonl")]
R = {}
for f in files:
    for g in glob.glob(f):
        for l in open(g, encoding="utf-8"):
            if l.strip():
                r = json.loads(l); R[(r["problem"], r["solver"], r["threads"], r["seed"])] = r
SOLU = json.loads((WT / "analysis/combo2_20261125/s2/solu.json").read_text())
SOLU.update({k: v for k, v in json.loads((WT / "analysis/bighighs_20261201/c/pw/solu.json").read_text()).items() if k not in SOLU})
KIND = json.loads((D / "kinds.json").read_text())
VIOL = 1e-6


def pgap(z, ref):
    if z is None or ref is None or not math.isfinite(z):
        return 1.0
    if abs(z - ref) <= 1e-9 * max(1.0, abs(ref)):
        return 0.0
    if z * ref < 0:
        return 1.0
    return min(1.0, abs(z - ref) / max(abs(z), abs(ref)))


def usable(r):
    res = r["result"]
    v = res.get("viol")
    return not (v is not None and v > VIOL)


def integral(r, ref, tl):
    res = r["result"]
    tr = [(min(t, tl), z) for t, z in (res.get("trace") or [])] if usable(r) else []
    acc, t_prev, g_prev = 0.0, 0.0, 1.0
    for t, z in tr:
        acc += g_prev * (t - t_prev); t_prev, g_prev = t, pgap(z, ref)
    acc += g_prev * (tl - t_prev)
    return acc / tl


def final(r, ref):
    res = r["result"]
    if not usable(r):
        return 1.0
    z = res.get("objective")
    if not isinstance(z, (int, float)):
        tr = res.get("trace") or []
        z = tr[-1][1] if tr else None
    return pgap(z, ref)


def first(r, tl):
    t = r["result"].get("first_solution_time")
    return min(t, tl) if isinstance(t, (int, float)) and math.isfinite(t) and usable(r) else tl


def proved(r):
    return str(r["result"].get("status") or "") == "optimal"


def wrong(r, ref, sol):
    """最適と返したのに既知の最適値と合わない、または実行可能と分かっている問題を実行不能と返した"""
    if str(r["result"].get("status") or "") == "infeasible":
        return True
    return proved(r) and sol["kind"] == "opt" and (not usable(r) or final(r, ref) > VIOL)


def trace_ok(r):
    """当方の履歴の最後の値が最後の目的値と合うか (CP-SAT は最後の値を objective で置き換えているので常に合う)"""
    res = r["result"]
    tr = res.get("trace") or []
    z = res.get("objective")
    if not tr:
        return not isinstance(z, (int, float))
    return isinstance(z, (int, float)) and abs(z - tr[-1][1]) <= 1e-6 * max(1.0, abs(z))


def group(p):
    k = KIND.get(p, {})
    base = k.get("kind", "?")
    return base, ("sppc" if k.get("sppc", 0) > 0.5 else "other")


rows = collections.defaultdict(list)
nviol = collections.Counter(); crash = []
for (p, s, th, seed), r in R.items():
    if s != "ours":
        continue
    c = R.get((p, "cpsat", th, seed))
    if c is None:
        continue
    sol = SOLU.get(p)
    if not sol or sol["kind"] == "inf":
        continue
    ref = sol["value"]; tl = r["tl"]
    for x, name in ((r, "ours"), (c, "cpsat")):
        st = str(x["result"].get("status") or "")
        if st in ("crash", "fetch_error", "read_error", "model_invalid"):
            crash.append((p, name, th, st))
    if not usable(c):
        nviol[th] += 1
    rows[th].append(dict(p=p, seed=seed, g=group(p), io=integral(r, ref, tl), ic=integral(c, ref, tl), fo=final(r, ref), fc=final(c, ref),
                         to=first(r, tl), tc=first(c, tl), viol=c["result"].get("viol"),
                         po=proved(r), pc=proved(c), wo=wrong(r, ref, sol), wc=wrong(c, ref, sol),
                         zo=r["result"].get("objective"), zc=c["result"].get("objective"), ref=ref, tok=trace_ok(r),
                         so=r["result"].get("status"), sc=c["result"].get("status")))
print(f"行 {len(R)}、crash・読み込み失敗・model_invalid {len(crash)} {crash[:12]}")


def sgm(xs, sh=1.0):
    return math.exp(sum(math.log(x + sh) for x in xs) / len(xs)) - sh


def line(name, L):
    n = len(L)
    if not n:
        return
    T = [x for x in L if x["tok"]]; nt = len(T)
    if not nt:
        T = [dict(io=0.0, ic=0.0, to=0.0, tc=0.0)]
    w = sum(1 for x in L if x["tok"] and x["ic"] < x["io"] - 1e-9); lo = sum(1 for x in L if x["tok"] and x["ic"] > x["io"] + 1e-9)
    wf = sum(1 for x in L if x["fc"] < x["fo"] - 1e-9); lf = sum(1 for x in L if x["fc"] > x["fo"] + 1e-9)
    mo = sum(x["io"] for x in T) / len(T); mc = sum(x["ic"] for x in T) / len(T)
    fo = sum(x["fo"] for x in L) / n; fc = sum(x["fc"] for x in L) / n
    so = sum(1 for x in L if x["fo"] == 0.0); sc = sum(1 for x in L if x["fc"] == 0.0)
    ho = sum(1 for x in L if x["fo"] < 1.0); hc = sum(1 for x in L if x["fc"] < 1.0)
    t1o = sgm([x["to"] for x in T]); t1c = sgm([x["tc"] for x in T])
    po = sum(x["po"] for x in L); pc = sum(x["pc"] for x in L); wo = sum(x["wo"] for x in L); wc = sum(x["wc"] for x in L)
    print(f"| {name} | {n} | {nt} | {mo:.4f} | {mc:.4f} | {w} / {lo} | {fo:.4f} | {fc:.4f} | {wf} / {lf} | {so} / {sc} | {ho} / {hc} | {t1o:.2f} / {t1c:.2f} | {po} ({wo}) / {pc} ({wc}) | {sum(1 for x in L if x["sc"] == "infeasible")} |")


for th in sorted(rows):
    L = rows[th]
    print(f"\n== {th} スレッド (CP-SAT の解の破れ > {VIOL:g}: {nviol[th]} 回。左が当方、右が CP-SAT)\n")
    print("| 型 | 組 | PI の組 | 当方 PI | CP-SAT PI | PI で CP-SAT 勝ち / 負け | 当方 主ギャップ | CP-SAT 主ギャップ | 主ギャップで CP-SAT 勝ち / 負け | 既知の値に届いた | 解あり | 最初の解 SGM 秒 (ずらし 1) | 最適性の証明 (食い違い。実行不能の誤りも含む) | CP-SAT が実行不能と返した |")
    print("|---|---:|---:|---:|---:|---|---:|---:|---|---|---|---|---|---:|")
    line("全部", L)
    line("整数だけ (bin+int)", [x for x in L if x["g"][0] in ("bin", "int")])
    for k in ("bin", "int", "mixed"):
        line(k, [x for x in L if x["g"][0] == k])
        for s in ("sppc", "other"):
            line(f"{k} ・{s}", [x for x in L if x["g"] == (k, s)])
    B = sorted({x["p"] for x in L if not x["tok"]})
    print(f"\n当方の履歴が最後の目的値と合わず、PI・最初の解から外した組 ({sum(1 for x in L if not x['tok'])} 組): {' '.join(B)}")
    W = [x for x in L if x["wo"] or x["wc"]]
    print(f"\n証明が既知の最適値と食い違う回 ({len(W)} 回):")
    for x in sorted(W, key=lambda x: x["p"]):
        print(f"  {x['p']} [{x['g'][0]}] 既知 {x['ref']}  当方 {x['so']} {x['zo']}  CP-SAT {x['sc']} {x['zc']}"
              + (f"  viol {x['viol']:.1e}" if x['viol'] else ""))
    if PERPROB:
        print("\n問題ごと (PI 当方 / CP-SAT、主ギャップ 当方 / CP-SAT、CP-SAT の差が大きい順):")
        for x in sorted(L, key=lambda x: x["ic"] - x["io"]):
            print(f"  {x['p']} [{x['g'][0]},{x['g'][1]}]{'' if x['tok'] else ' (履歴外し)'} PI {x['io']:.3f} / {x['ic']:.3f}  gap {x['fo']:.4f} / {x['fc']:.4f}  first {x['to']:.1f} / {x['tc']:.1f}"
                  + (f"  viol {x['viol']:.1e}" if x['viol'] else ""))
