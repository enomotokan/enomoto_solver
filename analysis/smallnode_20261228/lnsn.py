"""木の大近傍探索を呼んだ回数・改善した回数・手間の秒を、残したログの「ALNS-CP arms」の行から腕ごとに並べる。
python3 lnsn.py <結果.jsonl>  (ログは <結果>.log/)。1 走ごとに 回数/改善/手間の秒、時間切れなら暫定解も。"""
import json, re, sys
O = sys.argv[1]; D = {}
for l in open(O):
    d = json.loads(l); D[d["p"], d["arm"], d["seed"], d["tl"]] = d
short = lambda a: a.replace("ENOMOTO_MIP_TICKFILL=", "").replace("ENOMOTO_MIP_ALNSWIN=", "")
rows = {}
for (p, a, s, tl), d in D.items():
    t = open(f"{O}.log/{p}.{a}.s{s}.t{tl:g}.txt").read()
    m = re.findall(r"ALNS-CP arms \(calls/improved/work\): (.*)", t)
    v = [x.split("/") for x in re.findall(r"\d+/\d+/[\d.]+", m[-1])] if m else []
    c = f"{sum(int(x[0]) for x in v)}/{sum(int(x[1]) for x in v)}/{sum(float(x[2]) for x in v):.1f}"
    if d["status"] != "optimal": c += f" [{d['obj']:g}]"
    rows.setdefault((p, short(a)), []).append((int(s), c))
for (p, a), v in rows.items(): print(f"| {p} | {a} | " + " | ".join(c for _, c in sorted(v)) + " |")
