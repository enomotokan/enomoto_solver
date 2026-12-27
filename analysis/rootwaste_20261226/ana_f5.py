"""VBCLQ_E_ONCE の害の確かめ (res_f20.jsonl の種 1 と res_f5.jsonl の種 2・3)。問題・種ごとに切と入の解・下界・ノード・最初の解の秒と、
ログから解の時刻の並び (新しい暫定解の行の秒と値)・前処理が木に持ち越した学んだ衝突の本数"""
import gzip, json, re
from pathlib import Path
R = {}
for f in ("res_f20.jsonl", "res_f5.jsonl"):
    for l in open(f):
        r = json.loads(l); R[(r["problem"], r["seed"], r["tag"])] = r
P = ["academictimetablesmall", "satellites2-40", "neos-3216931-puriri", "icir97_tension", "satellites2-60-fs"]
def logi(tag, p, s):
    f = Path("logs") / f"{tag}_{p}_s{s}_ours.log.gz"
    if not f.exists(): return None, []
    t = gzip.open(f, "rt").read()
    c = re.findall(r"PRELCG: carried to the solver: (\d+) learned conflicts", t)
    inc = [(float(m[1]), float(m[0])) for m in re.findall(r"new incumbent (\S+) at node \d+ \(([0-9.]+)s\)", t)]
    return (int(c[-1]) if c else None), inc
for p in P:
    for s in (1, 2, 3):
        row = []
        for tag in ("f20_off", "f20_on"):
            r = R.get((p, s, tag))
            if not r: row.append("-"); continue
            x = r["result"]; conf, inc = logi(tag, p, s)
            seq = " ".join(f"{t:.0f}:{v:g}" for t, v in inc[:2] + (inc[-1:] if len(inc) > 2 else []))
            row.append(f"{x['objective']} / {x['bound']:.6g} / {x['nodes']} / 衝突 {conf} / [{seq}]")
        print(f"| {p} | {s} | {row[0]} | {row[1]} |")
