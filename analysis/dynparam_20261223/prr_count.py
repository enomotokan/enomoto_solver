"""試作 L の段 1: 数えのログ (logs/<札>_<問題>_s<種>_ours.log.gz) から、プロービングの後のかけ直しの回を拾って並べる。
python3 prr_count.py <札> [res.jsonl]
- PRRDIAG の行 (診断 ENOMOTO_MIP_DYNCOUNT=1): かけ直し 1 回の行の減りの割合 frac・手間 ticks・秒・採ったか。
- ほかに、かけ直さなかった回 (固定 0 本で飛ばす、PREMARG g で払う前に止める) を数える。
- 半分 (0.05)・2 倍 (0.2) で判断が変わる回 (0.05 ≤ frac < 0.2) に印 *。"""
import gzip, json, re, sys
from pathlib import Path
D = Path(__file__).resolve().parent
tag = sys.argv[1]
res = {}
if len(sys.argv) > 2:
    for l in open(sys.argv[2]):
        r = json.loads(l)
        if r["tag"] == tag: res[r["problem"]] = r["result"]
pat = re.compile(r"PRRDIAG depth=(\d+) m=(\d+)->(\d+) n=(\d+)->(\d+) nnz=(\d+)->(\d+) frac=([\d.]+) ticks=([\d.e+-]+) secs=([\d.]+) total_ticks=([\d.e+-]+) min_frac=([\d.]+) (\w+)")
rows = []; hit = set(); flip = set()
for f in sorted(D.glob(f"logs/{tag}_*_s1_ours.log.gz")):
    p = f.name[len(tag) + 1:-len("_s1_ours.log.gz")]
    txt = gzip.open(f, "rt", errors="replace").read()
    skip0 = len(re.findall(r"presolve again after probing: skipped \(probing fixed 0 columns\)", txt))
    pmg = len(re.findall(r"presolve again after probing: PREMARG g", txt))
    r = res.get(p, {})
    for m in pat.finditer(txt):
        d, m0, m1, n0, n1, z0, z1, fr, tk, sc, tt, mf, st = m.groups()
        fr = float(fr); sc = float(sc)
        fl = 0.05 <= fr < 0.2
        if st in ("discard", "use"): hit.add(p)
        if fl: flip.add(p)
        rows.append((p, int(d), int(m0), int(m1), int(z0), int(z1), fr, float(tk), sc, st, fl, skip0, pmg, r.get("status"), r.get("time"), r.get("root_lp_time")))
print("| 問題 | 回 | 行 | 非零 | 行の減り | 手間 (ticks) | 秒 | 判断 | 半分・2 倍で変わる | 結果 | 秒 | 根の LP 秒 |")
print("|---|---|---|---|---|---|---|---|---|---|---|---|")
for x in rows:
    p, d, m0, m1, z0, z1, fr, tk, sc, st, fl, s0, pg, rs, t, rl = x
    print(f"| {p} | {d} | {m0} → {m1} | {z0} → {z1} | {100*fr:.1f}% | {tk:.2e} | {sc:.3f} | {st} | {'*' if fl else ''} | {rs} | {t if t is None else round(t, 1)} | {rl if rl is None else round(rl, 3)} |")
print()
print(f"かけ直した回 {len(rows)} ({len(hit)} 問)。捨てた回 {sum(x[9]=='discard' for x in rows)} ({len({x[0] for x in rows if x[9]=='discard'})} 問)、"
      f"採った回 {sum(x[9]=='use' for x in rows)} ({len({x[0] for x in rows if x[9]=='use'})} 問)。半分・2 倍で判断が変わる回 {sum(x[10] for x in rows)} ({len(flip)} 問: {', '.join(sorted(flip))})")
print(f"捨てた回の秒の和 {sum(x[8] for x in rows if x[9]=='discard'):.2f} 秒、採った回の秒の和 {sum(x[8] for x in rows if x[9]=='use'):.2f} 秒")
