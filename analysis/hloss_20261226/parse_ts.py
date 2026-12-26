"""通しの秒つきのログ (run_ts.py、札 tsd・tsr・tsl) から、根 1 回ごとの段の秒と、2 回目からの根で成果が 0 だった秒を出す。python3 parse_ts.py → roots.md・roots.json
段: 前処理 (プロービングを除く)・プロービング・根の LP・分離・カットの LP など (カットのループの残り)・LCG (根の中の全部)・解探し・根の後 (LP プロービング・強分枝の用意・判定)。
成果 0 とするもの (2 回目からの根だけ):
- プロービング: その回で固定も締めも 0 のもの。
- 根の LP の前の FJ: 前のカットをプールへ戻してから根の LP の用意までの秒 (ほぼ FJ。解を出さなかった回だけ)。秒は「前処理」の欄に入っている。
- カット: 下界が、それまでの最良 (前の根・前の木) を越えるまでのラウンドの秒。越えなければループ全部。
- 解探し: 「none」で終わったものの秒。
- LCG: その根で LCG が暫定解を 1 つも出さなければ、その根の LCG の秒全部。
前処理の残りと根の LP は、固定で問題が縮んだ後に要る仕事なので成果 0 に数えない (秒は別の欄に出す)。"""
import gzip, json, re
from pathlib import Path
F = lambda p, s: (lambda m: float(m[1]) if m else None)(re.search(p, s))
def parse(f):
    P = []; c = None; best = -1e300; T = None
    def new(t, k): 
        d = dict(k=k, t0=t, pre=0, probe=0, probe0=0, lp=0, sep=0, cut=0, cut0=0, lcg=0, heur=0, heur0=0, fj0=0, tail=0, best0=best, rounds=0, lcgsol=0, finds=[]); P.append(d); return d
    c = new(0.0, 0); tp = tl = tc = th = None; prev = None; inloop = 0; done = False
    for l in gzip.open(f, "rt", errors="replace"):
        m = re.match(r"\[ *([\d.]+)\] (.*)$", l)
        if not m:
            if l.startswith("{"):
                try: T = json.loads(l)
                except ValueError: pass
            continue
        t, s = float(m[1]), m[2]
        if "sub-MIP" in s: continue
        if m := re.match(r"MIP: restart (\d+) \((\d+) of", s):
            if not done: c["tail"] += t - (th or tc or tl or tp or c["t0"]); c["end"] = t
            else: c["tree"] = t - c["end"]
            c = new(t, int(m[1])); c["newly"] = int(m[2]); tp = tl = tc = th = None; done = False; continue
        if s.startswith("TRSTAT: due") or s.startswith("TRSTAT: tree"):
            v = F(r" lb (-?[\d.e+]+)", s)
            if v is not None: best = max(best, v)
            if s.startswith("TRSTAT: tree") and not done:
                c["tail"] += t - (th or tc or tl or tp or c["t0"]); c["end"] = t; done = True
            continue
        if done: continue
        if m := re.match(r"MIP: PRELCG P: probing by the LCG engine: .*?(\d+) fixed, (\d+) bounds tightened.*\(([\d.]+)s,", s):
            x = float(m[3]); c["probe"] += x
            if int(m[1]) == int(m[2]) == 0: c["probe0"] += x
        elif s.startswith("MIP: ROOTLCG: ") and (x := F(r"\(([\d.]+)s in this call", s)) is not None: c["lcg"] += x
        elif "cuts from before the restart put in the cut pool" in s: c["pool"] = t
        elif s.startswith("MIP: root LP basis from the presolve LP probing"):
            if "pool" in c and not c.get("fjsol"): c["fj0"] = t - c["pool"]
        elif s.startswith("MIP: feasibility jump found"): c["fjsol"] = 1
        elif s.startswith("MIP: SHRINK presolve end") and tp is None: tp = t; c["pre"] = t - c["t0"] - c["probe"]; c["lcg_pre"] = c["lcg"]
        elif s.startswith("MIP: SHRINK root LP end") and tl is None: tl = t; c["lp"] = t - (tp or c["t0"]) - (c["lcg"] - c.get("lcg_pre", 0)); inloop = c["lcg"]; prev = t
        elif m := re.match(r"MIP: cut round \d+: \d+ cuts .*sep ([\d.]+)s.*obj (-?[\d.e+-]+) \(", s):
            c["sep"] += float(m[1]); c["rounds"] += 1; v = float(m[2]); c["lb"] = v
            if v <= c["best0"] + 1e-6 * max(1, abs(c["best0"])): c["cut0"] = t - tl
        elif s.startswith("MIP: cut loop done") and tc is None and tl is not None:
            tc = t; c["loop"] = t - tl; c["cut"] = c["loop"] - c["sep"] - (c["lcg"] - inloop)
            if c.get("lb", -1e300) > best: best = c["lb"]
        elif m := re.match(r"MIP: root heuristic (.*?): (none|found).*\(([\d.]+)s\)", s):
            c["heur"] += float(m[3]); c["heur0"] += float(m[3]) * (m[2] == "none")
        elif s.startswith("MIP: after root heuristics"): th = t
        elif m := re.match(r"MIP: new incumbent (\S+) at node 0 .*\[(.*)\]", s):
            if m[2] != "tree": c["finds"].append(m[2])
            if "LCG" in m[2]: c["lcgsol"] += 1
    if not done: c["tail"] += max(0, (T["time"] if T else t) - (th or tc or tl or tp or c["t0"])); c["end"] = T["time"] if T else t
    for d in P:
        d["root"] = d["end"] - d["t0"]; d["lcg0"] = 0 if d["lcgsol"] else d["lcg"]
        # 根の発見法の段のうち名前の行に出ない秒は tail に入れない (heur の計は名前の行の和)
        d["cut0"] = min(d["cut0"], d.get("loop", 0)); d["zero"] = d["fj0"] + d["probe0"] + d["cut0"] + d["heur0"] + max(0, d["lcg0"] - d["cut0"] * (d["lcg0"] > 0))
    return P, T
if __name__ == "__main__":
    D = Path("logs"); out = {}
    print("| 走 | 秒 (ノード) | 2 回目からの根の数 | 計 (秒) | 前処理 | プロービング | 根の LP | 分離 | カットの LP など | LCG | 解探し | 根の後 | 成果 0 の秒 (根の LP の前の FJ / プロービング / カット / 解探し / LCG) |\n|" + "---|" * 13)
    for f in sorted(D.glob("ts[drl]_*_ours.log.gz"), key=lambda f: (f.name.split("_", 1)[1], "drl".index(f.name[2]))):
        P, T = parse(f); out[f.name[:-12]] = dict(P=P, T=T); Q = P[1:]
        if not T: continue
        g = lambda k: sum(d.get(k, 0) for d in Q)
        print(f"| {f.name[:-12]} | {'>' if T['status'] == 'time_limit' else ''}{T['time']:.1f} ({T['nodes']}) | {len(Q)} | {g('root'):.1f} | " + " | ".join(f"{g(k):.1f}" for k in ("pre", "probe", "lp", "sep", "cut", "lcg", "heur", "tail")) + f" | {g('zero'):.1f} ({g('fj0'):.1f} / {g('probe0'):.1f} / {g('cut0'):.1f} / {g('heur0'):.1f} / {g('lcg0'):.1f}) |")
    json.dump(out, open("roots.json", "w"))
