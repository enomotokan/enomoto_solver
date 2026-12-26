"""木の大近傍探索 (ALNS-CP) の当たり方: python alns.py。本体のログ (種 1) から、呼び出し数・当たり・手間秒・壁時計の割合と、
「前が当たり」の次の当たり率と「前が外れ」の次の当たり率、ほかの出どころを含む最後の改善までの当たりの数。"""
import gzip, json, re
print("| 問題 | 呼び出し | 当たり | 壁時計 (秒) | 木に対する割合 | 当たりの次の当たり率 | 外れの次の当たり率 | 改善のうち ALNS |\n|" + "---|" * 8)
for p in json.load(open("list.json")):
    s = gzip.open(f"logs/a_{p}_s1_ours.log.gz", "rt", errors="replace").read()
    c = [(m[1] == "true", float(m[2])) for m in re.finditer(r"^MIP:   ALNS-CP tid 0 .* improved (true|false) .*?\(([\d.]+)s\)", s, re.M)]
    if len(c) < 5: continue
    T = json.loads([l for l in s.splitlines() if l.startswith("{")][0])["time"]
    a = [y[0] for x, y in zip(c, c[1:]) if x[0]]; b = [y[0] for x, y in zip(c, c[1:]) if not x[0]]
    inc = re.findall(r"^MIP: new incumbent \S+ at node [1-9]\d* .*\[(.*)\]", s, re.M)
    r = lambda v: f"{sum(v)}/{len(v)}"
    w = sum(x[1] for x in c)
    print(f"| {p} | {len(c)} | {sum(x[0] for x in c)} | {w:.1f} | {w / T:.0%} | {r(a)} | {r(b)} | {sum('ALNS' in i for i in inc)}/{len(inc)} |")
