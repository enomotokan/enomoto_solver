"""最初の再スタート (なければ根の終わり) の時の、暫定解の近さと固定の割合: python3 fixtab.py。暫定差 = |暫定解 − 最適| / |最適|、根差 = |最適 − 根の下界| / |最適|。opt の走は最適値が打ち切りに入っているので暫定差 0 とみる。"""
import gzip, json, re
from pathlib import Path
D = Path(__file__).resolve().parent; I = json.load(open(D / "groups.json"))["info"]; Q = {}
for r in map(json.loads, open(D / "res.jsonl")):
    p, o = r["problem"], I[r["problem"]]["opt"]; inc = None; t = None; fx = None; rs = False
    for l in gzip.open(D / "logs" / f"{r['arm']}_{p}.log.gz", "rt", errors="replace"):
        if "sub-MIP" in l: continue
        if m := re.match(r"MIP: new incumbent (\S+) at", l): inc = float(m[1])
        if m := re.match(r"MIP: restart 1 \((\d+) of (\d+) .*\(([\d.]+)s\)$", l.strip()): fx, t, rs = int(m[1]) / int(m[2]), float(m[3]), True; break
        if (m := re.search(r"SHRINK root end: restart 0, t ([\d.]+)s, incumbent (\S+), fixed integer columns (\d+), free columns \d+ of (\d+)", l)): fx, t = int(m[3]) / int(m[4]), float(m[1])
    Q[p, r["arm"]] = (fx, t, rs, None if inc is None or o == 0 else abs(inc - o) / abs(o), r["result"].get("root_bound"))
print("| 問題 | 根差 (opt) | opt: 固定% (秒、再) | def: 暫定差 → 固定% (秒、再) |\n|---|---|---|---|")
g = lambda q: "—" if not q or q[0] is None else f"{100 * q[0]:.0f}% ({q[1]:.0f}s{'、再' if q[2] else ''})"
for p in dict.fromkeys(k[0] for k in Q):
    a, d = Q.get((p, "opt")), Q.get((p, "def")); o = I[p]["opt"]
    if not a: continue
    rb = "—" if a[4] is None or not o else f"{100 * abs(o - a[4]) / abs(o):.2f}%"
    print(f"| {p} | {rb} | {g(a)} | {'—' if not d else ('解なし' if d[3] is None else f'{100 * d[3]:.2f}%') + ' → ' + g(d)} |")
