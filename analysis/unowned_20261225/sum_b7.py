"""先端 (tip7_t1) と POLISH_KEEP=w (w7_t1) の比べ (res_b7.jsonl)。python3 sum_b7.py"""
import gzip, json, os, re
D = os.path.dirname(os.path.abspath(__file__)) + "/"
R = {}
for l in open(D + "res_b7.jsonl"):
    d = json.loads(l); R.setdefault((d["problem"], d["seed"]), {})[d["tag"]] = d
for (p, s), a in sorted(R.items()):
    for t in ("tip7_t1", "w7_t1"):
        if t not in a: continue
        x = a[t]["result"]; L = gzip.open(D + f"logs/{t}_{p}_s{s}_ours.log.gz", "rt", errors="replace").read()
        w = re.search(r"POLISH_WARM: LPs (\d+) .*?, ([\d.]+)s, (\d+) iters", L); k = re.search(r"POLISH_KEEP: given (\d+), fell back (\d+).*?stopped against the cold work (\d+)", L)
        r = [(float(c), float(v)) for c, v in re.findall(r"POLISH_RACE: cold ([\d.]+) .*?whole ([\d.]+)", L)]
        mx = max((v / c for c, v in r if c > 0), default=None)
        print(p, s, t, x["status"], "%.1f" % x["time"], x["objective"], x["bound"], "nodes", x["nodes"], "polish", w and w.groups(), "keep", k and k.groups(), "race", len(r), "max W/C", mx and round(mx, 2), "cap", L.count("warm hit the cap"), "RESOLVE", len(re.findall(r"RISE_RESOLVE.*(?:fired|again)", L)))
