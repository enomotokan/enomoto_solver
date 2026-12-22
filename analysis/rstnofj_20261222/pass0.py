#!/usr/bin/env python3
"""雑音の目安: 1T で両腕とも同じ道を通る区間 (最初の再スタートの行「MIP: restart 1 (」まで) の秒の比 rsnf/def。RSTNOFJ は再スタートの後でしか
効かないので、この区間の違いは台の揺れと回す順 (既定の直後に RSTNOFJ) の分だけ。出力: pass0.json と標準出力"""
import gzip, json, math, os, re
D = os.path.dirname(os.path.abspath(__file__))
T = re.compile(r"^\[\s*([0-9.]+)\] (MIP: restart 1 \()")


def t1(path):
    if not os.path.exists(path):
        return None
    with gzip.open(path, "rt", errors="replace") as f:
        for line in f:
            m = T.match(line)
            if m:
                return float(m.group(1))
    return None


o = json.load(open(os.path.join(D, "parse.json")))
out = []
for e in o:
    if e["threads"] != 1:
        continue
    a = t1(os.path.join(D, "logs", f"{e['problem']}_s{e['seed']}_t1_def.log.gz"))
    b = t1(os.path.join(D, "logs", f"{e['problem']}_s{e['seed']}_t1_rsnf.log.gz"))
    if a and b and a > 5:
        out.append(dict(problem=e["problem"], seed=e["seed"], host=e["host"], def_t=a, rsnf_t=b, ratio=b / a))
json.dump(out, open(os.path.join(D, "pass0.json"), "w"), indent=1)
for h in sorted({x["host"] for x in out}) + [None]:
    v = [x["ratio"] for x in out if h is None or x["host"] == h]
    gm = math.exp(sum(map(math.log, v)) / len(v))
    print(h or "all", len(v), f"gm {gm:.3f}", f"min {min(v):.2f} max {max(v):.2f}", "rsnf 遅い", sum(r > 1.05 for r in v), "速い", sum(r < 0.95 for r in v))
for x in sorted(out, key=lambda x: x["ratio"]):
    print(f"  {x['problem']} {x['seed']} {x['host']} {x['def_t']:.1f} {x['rsnf_t']:.1f} {x['ratio']:.2f}")
