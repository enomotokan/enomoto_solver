"""根のカットの選び方の比べ (CUTSEL_PROBE) の中身を、診断 ENOMOTO_MIP_DEBUG_CUTSEL_PROBE=x のログ (logs/*_def_x_tl600.log) から読む:
python analysis/lpstrong_20261218/probescan.py [印 (既定 def_x)]
- 各問題で、既定 (default) と pool の側のラウンドごとの伸び (前のラウンドからの上がり) と選んだ本数を並べる。
- 「1 本で決まる」: 勝った側の最大の 1 ラウンドの上がりが、勝ちの差 (勝った側の伸び − 負けた側の伸び) を超え、そのラウンドで選んだ本数が 1 本。
  (そのラウンドがなければ判定が逆になりうる。上がりの比べは同じラウンド数でなく、それぞれの側の終わりまで)
- 比べがない問題 (根で解けた・飛ばした) は数だけ出す。"""
import re, sys, glob, json
from pathlib import Path
D = Path(__file__).resolve().parent
tag = sys.argv[1] if len(sys.argv) > 1 else "def_x"
PRE = re.compile(r"CUTSEL_PROBE_DIAG: pool (true|false) round (\d+): obj (\S+) chosen (\d+):")
POST = re.compile(r"CUTSEL_PROBE_DIAG: pool (true|false) round (\d+): after LP obj (\S+) gain (\S+)")
DEC = re.compile(r"cut selection probe \((\d+) rounds\): default (\d+) cuts gain (\S+) \(.*pool (\d+) cuts gain (\S+) \(.*-> (pool|default) \(rule (\w+)")
out, none = [], []
for F in sorted(glob.glob(str(D / "logs" / f"*_t1_s1_{tag}_tl600.log"))):
    prob = Path(F).name.split("_t1_s1_")[0]
    side = {"true": {}, "false": {}}
    dec = None
    for l in open(F, errors="replace"):
        m = PRE.search(l)
        if m:
            side[m[1]].setdefault(int(m[2]), {})["n"] = int(m[4])
            continue
        m = POST.search(l)
        if m:
            side[m[1]].setdefault(int(m[2]), {})["g"] = float(m[4])
            continue
        m = DEC.search(l)
        if m:
            dec = dict(k=int(m[1]), gd=float(m[3]), gp=float(m[5]), pick=m[6], rule=m[7])
    if dec is None:
        none.append(prob)
        continue
    inc = {}
    for s, rs in side.items():
        prev, lst = 0.0, []
        for r in sorted(rs):
            g = rs[r].get("g")
            if g is None:
                break
            lst.append((r, g - prev, rs[r].get("n", 0)))
            prev = g
        inc[s] = lst
    win = "true" if dec["pick"] == "pool" else "false"
    los = "false" if win == "true" else "true"
    gw, gl = (dec["gp"], dec["gd"]) if win == "true" else (dec["gd"], dec["gp"])
    margin = gw - gl
    best = max(inc[win], key=lambda t: t[1], default=(None, 0.0, 0))
    scale = max(abs(gw), abs(gl), 1e-9)
    one = best[2] == 1 and best[1] > margin > 1e-9 * scale
    fewer = best[1] > margin > 1e-9 * scale
    out.append(dict(problem=prob, pick=dec["pick"], gd=dec["gd"], gp=dec["gp"], margin=margin, rel=margin / scale,
                    best_round=best[0], best_inc=best[1], best_n=best[2], one_cut=one, best_gt_margin=fewer,
                    nd=sum(t[2] for t in inc["false"]), np=sum(t[2] for t in inc["true"]),
                    rd=len(inc["false"]), rp=len(inc["true"]),
                    max1=max([t[2] for t in inc["false"] + inc["true"]], default=0)))
json.dump(out, open(D / f"probescan_{tag}.json", "w"), ensure_ascii=False, indent=0)
print("比べあり", len(out), "比べなし", len(none))
print("pool を選ぶ", sum(o["pick"] == "pool" for o in out), "default を選ぶ", sum(o["pick"] == "default" for o in out))
print("勝ちの差 0 (同点・両方 0)", sum(o["margin"] <= 1e-12 for o in out))
print("勝った側の最大の 1 ラウンドが差を超える (同点を除く)", sum(o["best_gt_margin"] for o in out), "うちそのラウンドが 1 本", sum(o["one_cut"] for o in out))
print("どのラウンドも 1 本だけ (両側)", sum(o["max1"] <= 1 for o in out))
for o in sorted(out, key=lambda o: o["problem"]):
    if o["one_cut"]:
        print(f"  {o['problem']}: {o['pick']} gain d {o['gd']:.4g} p {o['gp']:.4g} 差 {o['margin']:.4g} 最大 {o['best_inc']:.4g} (r{o['best_round']}, {o['best_n']} 本) 本数 d {o['nd']} p {o['np']}")
