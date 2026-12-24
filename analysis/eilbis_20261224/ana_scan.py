# res_scan.jsonl の集計: 問題ごとに既定 (def) と CLQTAB=0+CLQEXT_ROWS=0 (off2) の根を並べ、最初のカットの輪の終わりの上界の差を
# 根の LP からの伸びに対する比で見る。型 = off2 の伸びが def の伸びより 10% 以上大きく、絶対差が |根の LP| の 1e-4 を越えるもの
import json, collections
R = collections.defaultdict(dict)
for l in open("analysis/eilbis_20261224/res_scan.jsonl"):
    r = json.loads(l); R[r["problem"]][r["arm"]] = r
def f(v, k=".4g"): return "-" if v is None else format(v, k)
hdr = f"{'問題':22s} {'根LP':>11s} {'輪def':>11s} {'輪off2':>11s} {'伸びoff2/def':>11s} 選び方 def/off2 {'辺def':>10s} {'辺off2':>10s} 非零 def/off2  40秒 def/off2"
print(hdr); worse = []; better = []; same_probe = 0
for p, a in R.items():
    if "def" not in a or "off2" not in a: continue
    d, o = a["def"], a["off2"]
    lp = d["root_lp"] if d["root_lp"] is not None else o["root_lp"]
    gd = (d["cutloop"] - lp) if d["cutloop"] is not None and lp is not None else None
    go = (o["cutloop"] - lp) if o["cutloop"] is not None and lp is not None else None
    # 最小化に合わせて上界の伸びは正 (最大化の問題は内部で最小化なのでそのまま)
    ratio = (go / gd) if gd and go is not None and abs(gd) > 1e-9 else None
    tag = ""
    if gd is not None and go is not None and abs(go - gd) > 1e-4 * max(1, abs(lp)):
        if go > gd * 1.1 + 1e-12: tag = "  <- off2 が強い"; worse.append(p)
        elif gd > go * 1.1 + 1e-12: tag = "  <- 既定が強い"; better.append(p)
    st = lambda r: f"{(r['status'] or '-')[:3]} {f(r['time'], '.1f')}"
    print(f"{p:22s} {f(lp, '.6g'):>11s} {f(d['cutloop'], '.6g'):>11s} {f(o['cutloop'], '.6g'):>11s} {f(ratio, '.3f'):>11s} {str(d['probe']):>7s}/{str(o['probe']):7s} {f(d['edges_max'], 'd'):>10s} {f(o['edges_max'], 'd'):>10s} {f(d['clqext_nnz'], 'd')}/{f(o['clqext_nnz'], 'd')}  {st(d)} / {st(o)}{tag}")
print(f"\n問題 {len(R)}。off2 (CLQTAB=0+CLQEXT_ROWS=0) の根のカットの輪が既定より 10% 以上強い: {len(worse)} 問 {worse}")
print(f"既定が 10% 以上強い: {len(better)} 問 {better}")
