"""他のソルバーが解けて、当方が解けない・大きく遅い問題の洗い出し: python gap.py > gap.txt (gap.json も書く)。

材料:
- 当方: rel240 (240 問・600 秒・種 1)。差し替え後 (res_retake_dlfix・sq47 で置き換え、analysis/rel240_20261202/summ.py と同じ読み方)。
  主に def_t4。def_t1・cand_t4・cand_t1 も添える。
- 手元の HiGHS 1.15.1 (vshighs_20261117、4 スレッド・600 秒・種 1、Mittelmann 186 問)、手元の SCIP 10.0.2 (vsscip_20261117、逐次・600 秒・種 1)。
  計測の機械 (と版) は rel240 と違いうる。
- Mittelmann (12 スレッド・7200 秒、加工した問題): 秒を F = 0.79 (analysis/bench_pos_20261202、SCIP の橋) で割って手元の秒に直す。参考。
- MIPLIB 2017 の一覧 (analysis/instsets_20261203/raw/miplib2017_collection.csv): 列の型・非零・タグ。

一覧:
- A: 当方 def_t4 が 600 秒で解けず、手元の HiGHS か Mittelmann の COPT (600 秒相当) が解けた問題。
- B: 両方解けて、当方 def_t4 が手元の HiGHS か COPT (600 秒相当) の 5 倍以上遅い問題 (ずらし 1 秒の比 (t+1)/(t'+1))。
問題ごとに、主ギャップ (暫定解 対 既知の値) と双対ギャップ (下界 対 既知の値)、根の双対ギャップ、ノード数、最初の解の時刻を出し、
「解探しで負け」(主ギャップ > 1e-4 か解なし) と「下界で負け」(双対ギャップ > 1e-4) に分ける。"""
import csv, glob, json, math, os
from collections import Counter, defaultdict
from pathlib import Path
D = Path(__file__).resolve().parent
A = D.parent
TL, F = 600.0, 0.79

def load_rel240():
    files = [A / "rel240_20261202/res_s*.jsonl", A / "rel240_20261202/res_retake_sq47.jsonl", A / "rel240_20261202/res_retake_dlfix.jsonl"]
    BAD = {("square47", "t1", 8)}
    R = {}
    for f in files:
        for g in sorted(glob.glob(str(f))):
            for l in open(g):
                if not l.strip(): continue
                r = json.loads(l); key = (r["problem"], r["cfg"])
                if (r["problem"], r["cfg"][-2:], r.get("shard")) in BAD and not r.get("retake"): continue
                if key in R and R[key].get("retake") and not r.get("retake"): continue
                if key not in R or r.get("retake") or str(r["result"].get("status") or "").lower() not in ("crash", "fetch_error"):
                    R[key] = r
    return R

def load_local(d, pat, cfg):
    out = {}
    for f in sorted(glob.glob(str(A / d / pat))):
        for l in open(f):
            if not l.strip(): continue
            r = json.loads(l)
            if r["cfg"] == cfg and r.get("seed", 1) == 1: out[r["problem"]] = r
    return out

def ok(r):
    s = str(r["result"].get("status") or "").lower()
    return s in ("optimal", "infeasible", "optimal solution found", "problem proven infeasible")

def tt(r):
    return min(r["result"].get("time") or TL, TL) if ok(r) else TL

def mitt():
    out = {}
    for f in glob.glob(str(A / "bench_pos_20261202/raw/modified.*.res")):
        k = Path(f).name.split(".")[1]
        for l in open(f):
            if l.startswith("p_"):
                c = l.split(); t = float(c[5]) / F
                out.setdefault(k, {})[c[0][2:]] = (t, c[6] == "ok" and t < TL)
    return out

def rgap(a, b):
    if a is None or b is None or (isinstance(a, float) and math.isinf(a)): return 1.0
    if a * b < 0: return 1.0
    return abs(a - b) / max(abs(a), abs(b), 1e-9) if (a != b) else 0.0

def main():
    R = load_rel240()
    HL = load_local("vshighs_20261117", "res_[MA]_s*.jsonl", "highs")
    SL = load_local("vsscip_20261117", "res_M_s*.jsonl", "scip")
    M = mitt()
    SOLU = json.load(open(A / "rel240_20261202/solu.json"))
    COL = {r["Instance"]: r for r in csv.DictReader(open(A / "instsets_20261203/raw/miplib2017_collection.csv"))}
    probs = sorted({p for p, c in R})
    rows = []
    for p in probs:
        o = R.get((p, "def_t4"))
        if not o: continue
        to, so = tt(o), ok(o)
        h = HL.get(p); th, sh = (tt(h), ok(h)) if h else (None, None)
        sc = SL.get(p); ts, ss = (tt(sc), ok(sc)) if sc else (None, None)
        mc = M["copt"].get(p); tc, scp = (min(mc[0], TL), mc[1]) if mc else (None, None)
        mh = M["highs"].get(p); tmh, smh = (min(mh[0], TL), mh[1]) if mh else (None, None)
        others = [(t, n) for t, s, n in ((th, sh, "HiGHS 手元"), (tc, scp, "COPT"), (tmh, smh, "HiGHS (M)")) if s]
        cat = None
        if not so and (sh or scp):
            cat = "A"
        elif so:
            ref = [(t, n) for t, s, n in ((th, sh, "HiGHS 手元"), (tc, scp, "COPT")) if s]
            if ref:
                tb, nb = min(ref)
                if (to + 1) / (tb + 1) >= 5: cat = "B"
        if cat is None: continue
        res = o["result"]; z = SOLU.get(p, {}); zs = z.get("value") if z.get("kind") in ("opt", "best") else None
        inf = z.get("kind") == "inf"
        pg = None if inf else (rgap(res.get("objective"), zs) if zs is not None else None)
        dg = None if inf else (rgap(res.get("bound"), zs) if zs is not None else None)
        rg = None if inf else (rgap(res.get("root_bound"), zs) if zs is not None else None)
        c = COL[p]
        ni, nc = int(c["Integers"]), int(c["Continuous"])
        typ = "0-1" if ni == 0 and nc == 0 else "整数" if nc == 0 else "混合"
        def cfgt(k):
            r = R.get((p, k)); return (round(tt(r), 1), ok(r)) if r else None
        rows.append(dict(problem=p, cat=cat, typ=typ, nnz=int(c["Nonz."]), rows=int(c["Constraints"]), cols=int(c["Variables"]),
                         nbin=int(c["Binaries"]), nint=ni, ncont=nc, tags=[t for t in c["Tags"].split("\n") if t], status_miplib=c["Status"],
                         ours=dict(t=round(to, 1), ok=so, status=res.get("status"), nodes=res.get("nodes"), pg=pg, dg=dg, rootgap=rg,
                                   first=res.get("first_solution_time"), root_lp_time=res.get("root_lp_time")),
                         t1=cfgt("def_t1"), cand4=cfgt("cand_t4"), cand1=cfgt("cand_t1"),
                         highs_loc=(round(th, 1), sh, h["result"].get("nodes")) if h else None,
                         scip_loc=(round(ts, 1), ss) if sc else None,
                         mitt={k: (round(min(M[k][p][0], 9999), 1), M[k][p][1]) for k in M if p in M[k]},
                         solu=z.get("kind")))
    json.dump(rows, open(D / "gap.json", "w"), indent=0, ensure_ascii=False)
    for cat, title in (("A", "A. 当方 def_t4 が解けず、手元の HiGHS か COPT (600 秒相当) が解けた"), ("B", "B. 両方解けて、当方 def_t4 が 5 倍以上遅い")):
        rs = [r for r in rows if r["cat"] == cat]
        print(f"\n## {title}: {len(rs)} 問\n")
        print("| 問題 | 型 | 非零 | 当方 4T 秒 (ノード) | 主ギャップ | 双対ギャップ | 根の双対ギャップ | 最初の解 秒 | 当方 1T | cand 4T | HiGHS 手元 秒 | SCIP 手元 | COPT・OPTV・HiGHS(M)・SCIPCO (600 秒相当) | 負け方 | タグ |")
        print("|---|---|---:|---|---:|---:|---:|---:|---|---|---|---|---|---|---|")
        for r in sorted(rs, key=lambda r: (r["typ"], r["nnz"])):
            o = r["ours"]
            f = lambda x: "—" if x is None else f"{x:.2g}" if x >= 1e-4 else "0"
            lose = []
            if r["solu"] != "inf":
                if o["pg"] is None or o["pg"] > 1e-4: lose.append("解")
                if o["dg"] is not None and o["dg"] > 1e-4: lose.append("下界")
            else:
                lose.append("実行不能の証明")
            if cat == "B": lose = ["速さ"] + ([] if not o["nodes"] else [])
            m = r["mitt"]
            ms = "・".join(f"{m[k][0]:.0f}{'' if m[k][1] else '×'}" if k in m else "—" for k in ("copt", "optverse", "highs", "scipco"))
            hl = f"{r['highs_loc'][0]:.0f}{'' if r['highs_loc'][1] else '×'} ({r['highs_loc'][2]})" if r["highs_loc"] else "—"
            sl = f"{r['scip_loc'][0]:.0f}{'' if r['scip_loc'][1] else '×'}" if r["scip_loc"] else "—"
            t1 = f"{r['t1'][0]:.0f}{'' if r['t1'][1] else '×'}" if r["t1"] else "—"
            c4 = f"{r['cand4'][0]:.0f}{'' if r['cand4'][1] else '×'}" if r["cand4"] else "—"
            tags = ",".join(t for t in r["tags"] if t not in ("benchmark", "benchmark_suitable", "mixed_binary", "binary", "general_linear"))
            print(f"| {r['problem']} | {r['typ']} | {r['nnz']:.1e} | {o['t']:.0f}{'' if o['ok'] else '×'} ({o['nodes']}) | {f(o['pg'])} | {f(o['dg'])} | {f(o['rootgap'])} | "
                  f"{'—' if o['first'] is None else round(o['first'], 1)} | {t1} | {c4} | {hl} | {sl} | {ms} | {'・'.join(lose)} | {tags} |")
    print("\n(× は 600 秒 (相当) で解けず。Mittelmann の秒は 7200 秒の結果を F = 0.79 で割った値。COPT・OPTV・HiGHS(M)・SCIPCO の順)")
    # 型ごとの数
    print("\n## 型ごとの数 (A + B)\n")
    tot = Counter(); cnt = Counter()
    COLb = [COL[p] for p in probs]
    for p in probs:
        c = COL[p]; ni, nc = int(c["Integers"]), int(c["Continuous"])
        tot["0-1" if ni == 0 and nc == 0 else "整数" if nc == 0 else "混合"] += 1
    for r in rows: cnt[(r["typ"], r["cat"])] += 1
    for t in ("0-1", "整数", "混合"):
        print(f"- {t}: A {cnt[(t, 'A')]}・B {cnt[(t, 'B')]} (240 問のうち {tot[t]})")
    tg = Counter(t for r in rows for t in r["tags"]); tg_all = Counter(t for p in probs for t in COL[p]["Tags"].split("\n") if t)
    print("\nタグ (A+B の数 / 240 問の数、割合の大きい順):")
    for t, n in sorted(tg.items(), key=lambda kv: -kv[1] / tg_all[kv[0]]):
        if tg_all[t] >= 5: print(f"  {t}: {n} / {tg_all[t]} ({n / tg_all[t]:.2f})")
    lose = Counter()
    for r in rows:
        if r["cat"] != "A" or r["solu"] == "inf": continue
        o = r["ours"]; a = o["pg"] is None or o["pg"] > 1e-4; b = o["dg"] is not None and o["dg"] > 1e-4
        lose["解だけ" if a and not b else "下界だけ" if b and not a else "両方" if a and b else "どちらも 1e-4 以内"] += 1
    print("\nA の負け方 (実行可能な問題):", dict(lose))

if __name__ == "__main__":
    main()
