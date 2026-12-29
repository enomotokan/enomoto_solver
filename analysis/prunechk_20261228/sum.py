"""P58 の走の記録 (runp.py の logs) から、検算の回数・落ちた回数・秒の割合と、道筋が札なしと同じかを出す: python3 sum.py 走の置き場"""
import glob, gzip, json, re, sys
D = sys.argv[1]
R = {}
for f in sorted(glob.glob(D + "/r?.jsonl")):
    for l in open(f): r = json.loads(l); R[r["problem"], r["tag"]] = r
def log(p, t): return gzip.open(f"{D}/logs/{t}_{p}_s1_ours.log.gz", "rt").read()
def path(p, t):
    x = [l for l in log(p, t).splitlines() if not l.startswith("MIP: PRUNECHK")]
    r = R[p, t]["result"]; return (r.get("status"), r.get("bound"), r.get("objective"), r.get("nodes"))
def pc(p, t):
    m = [l for l in log(p, t).splitlines() if l.startswith("MIP: PRUNECHK")]
    if not m: return None
    return [float(v) for v in re.findall(r"(?<![\w-])\d+(?:\.\d+)?", m[-1].split("cumulative):")[1])]
P = sorted({p for p, _ in R}); T = [t for t in ("g1", "g1o") if any((p, t) in R for p in P)]
for t in T:
    tot = [0.0] * 18; same = diff = tl = 0; rows = []
    for p in P:
        if (p, t) not in R or (p, "off") not in R: continue
        v = pc(p, t); a, b = path(p, "off"), path(p, t); T1 = R[p, t]["result"].get("time") or 0
        if v: tot = [x + y for x, y in zip(tot, v)]
        lim = "time_limit" in (a[0], b[0]); s = a == b
        tl += lim; same += s and not lim; diff += (not s) and not lim
        rows.append((p, a, b, T1, R[p, "off"]["result"].get("time"), v, lim, s))
    print(f"## {t}: 問題 {len(rows)}、解けて道筋が同じ {same}・違う {diff}、時間切れ {tl}")
    print("検算 (打切 最適 不能) 落ち×3 倍々で通過 解き直し 通過 下 上限 結論なし 非零 検算秒 解き直し秒 最適の検算 下げた 下界なし\n", [round(x, 3) for x in tot])
    for p, a, b, t1, t0, v, lim, s in rows:
        f = v and (v[3] + v[4] + v[5] + v[16] + v[17])
        if (not s and not lim) or f or a[0] != b[0] or (v and t1 and (v[13] + v[14]) / t1 > 0.01):
            print(f"{p:22} {a} {b} 秒 {t0:.1f}->{t1:.1f}", v and f"検算 {v[0]:.0f}/{v[1]:.0f}/{v[2]:.0f} 落ち {v[3]:.0f}/{v[4]:.0f}/{v[5]:.0f} 倍々 {v[6]:.0f} 直し {v[7]:.0f}: 通 {v[8]:.0f} 下 {v[9]:.0f} 上限 {v[10]:.0f} なし {v[11]:.0f} 最適 {v[15]:.0f}/{v[16]:.0f}/{v[17]:.0f} 割合 {100*v[13]/t1:.2f}%+{100*v[14]/t1:.2f}%" if t1 else v)
