"""RSTPREV=nr の今の先端 (8d482f0629、RR2FIX=WS が既定) での比べ (HEAD5 の依頼 2026-12-23、JCST)。
使い方: python3 summ_nrt.py [res_nrt_t4_JCST.jsonl] [res_nrt_t1_s1_JCST.jsonl]
- 行ごとに、ログ (logs/<札>_<問題>_s<種>_ours.log.gz) の MIP: RSTPREV の行を数え、nr が止めた回 (-> block n true ... r true) を数える。
- 比は (秒+10) の幾何平均 (nr / def)。時間切れは上限の秒。当たる組 = nr の腕で RSTPREV の行が出た組、止めた組 = nr が 1 回以上止めた組。
- P58 全体に直した比: 当たらない組を 1 として、P58 の 58 問 (× 種の数) で割る。"""
import gzip, json, math, re, sys
from pathlib import Path
D = Path(__file__).resolve().parent
ok = lambda s: s in ("optimal", "infeasible")
def scan(tag, p, s):
    f = D / "logs" / f"{tag}_{p}_s{s}_ours.log.gz"
    if not f.exists(): return None, None
    n = b = 0
    for l in gzip.open(f, "rt", errors="replace"):
        if l.startswith("MIP: RSTPREV"):
            n += 1
            m = re.search(r"block n (\w+) b \w+ r (\w+)", l)
            if m and m.group(1) == "true" and m.group(2) == "true": b += 1
    return n, b
def summ(fn, th):
    R = {}
    for l in open(D / fn):
        r = json.loads(l); R[(r["problem"], r["seed"], r["tag"].split("_")[1])] = r
    keys = sorted({(p, s) for p, s, _ in R if (p, s, "def") in R and (p, s, "nr") in R})
    print(f"== {fn} ({th}、{len(keys)} 組)")
    rows = []
    for p, s in keys:
        d, n = R[p, s, "def"]["result"], R[p, s, "nr"]["result"]
        tl = R[p, s, "def"]["tl"]
        td = d["time"] if ok(d["status"]) else tl; tn = n["time"] if ok(n["status"]) else tl
        hit, blk = scan(R[p, s, "nr"]["tag"], p, s)
        hitd, _ = scan(R[p, s, "def"]["tag"], p, s)
        same = d.get("nodes") == n.get("nodes") and d["status"] == n["status"]
        bad = d["status"] == "optimal" and n["status"] == "optimal" and abs(d["objective"] - n["objective"]) > 1e-6 * max(1, abs(d["objective"]))
        rows.append((p, s, td, tn, d.get("nodes"), n.get("nodes"), hit, blk, same, bad, d["status"], n["status"], hitd))
    for r in rows:
        if r[6] or not r[8] or r[9]:
            print(f"  {r[0]:22s} 種 {r[1]} def {r[10][:4]} {r[2]:6.1f}/{r[4]} nr {r[11][:4]} {r[3]:6.1f}/{r[5]}  RSTPREV {r[6]} 止め {r[7]}{'  目的値の食い違い' if r[9] else ''}")
    lr = lambda r: math.log((r[3] + 10) / (r[2] + 10))
    g = lambda v: math.exp(sum(v) / len(v)) if v else float("nan")
    hit = [lr(r) for r in rows if r[6]]; blk = [lr(r) for r in rows if r[7]]; nohit = [r for r in rows if not r[6]]
    print(f"  全組 {len(rows)}: {g([lr(r) for r in rows]):.3f}  当たる組 {len(hit)}: {g(hit):.3f}  止めた組 {len(blk)}: {g(blk):.3f}")
    print(f"  当たらない組 {len(nohit)}: ノード数・状態が同じ {sum(r[8] for r in nohit)}、def の腕に RSTPREV の行 {sum(1 for r in rows if r[12])}、目的値の食い違い {sum(r[9] for r in rows)}")
    return rows, hit
if __name__ == "__main__":
    a = sys.argv[1:] or ["res_nrt_t4_JCST.jsonl", "res_nrt_t1_s1_JCST.jsonl"]
    for fn in a:
        th = "1T" if "_t1_" in fn else "4T"
        if (D / fn).exists():
            rows, hit = summ(fn, th)
            seeds = len({r[1] for r in rows})
            print(f"  P58 全体に直した比 (当たらない組を 1、58 問 × {seeds} 種): {math.exp(sum(hit) / (58 * seeds)):.3f}")
