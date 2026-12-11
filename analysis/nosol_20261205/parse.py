"""ログ (logs/*.log.gz) から、600 秒の使い方の内訳と解探しの部品の回り方を取る: python parse.py > parse.txt (parse.json も書く)。
時刻はどれも solve_mip に入ってからの秒 (ログの (…s) の時計)。MPS の読み込みは入らない。
- 前処理: 入ってから「solving the root LP」まで (再スタートがあれば最初の 1 回目)。
- 根の LP: そこから最初の「root LP 値 (反復, 秒)」まで。
- 根のカット: そこから「ROOTCAP h」(根の発見法の始まり) まで (カット選びの試し・バックグラウンドのカットの始まりを含む)。
- 根の解探し: そこから「after root heuristics」まで。
- 根の残り: そこから「tree search with」まで (バックグラウンドのカットの待ち・再スタートの判定・根のノード)。
- 木: そこから終わりまで。途中で止まった段は、止まった時刻までを数える。"""
import gzip, json, re, sys
from pathlib import Path
D = Path(__file__).resolve().parent
NUM = r"(-?[0-9.]+(?:e[-+]?\d+)?)"
def parse(f):
    L = gzip.open(f, "rt", errors="replace").read().splitlines()
    r = dict(file=f.name, heur={}, inc=[], notes=[])
    def first(pat, after=0):
        for i in range(after, len(L)):
            m = re.search(pat, L[i])
            if m: return i, m
        return None, None
    i0, m = first(r"MIP: solving the root LP \(([0-9.]+)s\)"); r["t_pre"] = float(m.group(1)) if m else None
    i1, m = first(r"MIP: root LP " + NUM + r" \((\d+) iters, ([0-9.]+)s\)", i0 or 0) if i0 is not None else (None, None)
    r["t_rootlp"] = float(m.group(3)) if m else None; r["rootlp_iters"] = int(m.group(2)) if m else None
    i2, m = first(r"MIP: ROOTCAP h: .*\(([^()]*), ([0-9.]+)s\)$"); r["t_cuts"] = float(m.group(2)) if m else None
    i3, m = first(r"MIP: after root heuristics: incumbent (\S+) \(([0-9.]+)s\)"); r["t_heur"] = float(m.group(2)) if m else None
    i4, m = first(r"MIP: tree search with (\d+) threads? \(([0-9.]+)s\)")
    if m is None: i4, m = first(r"TRSTAT: tree start outer [0-9.]+ solve ([0-9.]+)")
    r["t_tree"] = float(m.groups()[-1]) if m else None
    _, m = first(r"MIP: solve returned (\S+) after ([0-9.]+)s"); out_end = float(m.group(2)) if m else None; r["ret"] = m.group(1) if m else None
    # 外の時計 (solve_mip に入ってから) と内の時計 (前処理の後から) の差 = 前処理の秒。TRSTAT にあればそれ、なければ終わりと内の最後の時刻の差
    _, m = first(r"TRSTAT: tree start outer ([0-9.]+) solve ([0-9.]+)")
    ts = [float(x) for l in L[(i0 or 0):] for x in re.findall(r"\(([0-9.]+)s\)", l) if "after its entry" not in l]
    if m: off = float(m.group(1)) - float(m.group(2))
    elif out_end is not None and ts: off = max(0.0, out_end - max(ts)); r["notes"].append("前処理の秒は終わりの差から")
    else: off = 0.0; r["notes"].append("前処理の秒が取れない")
    r["off"] = off
    r["t_end"] = (out_end - off) if out_end is not None else (max(ts) if ts else None)
    # 進み (最後のノードの行)
    prog = [l for l in L if re.match(r"MIP: +[0-9.]+s nodes", l)]
    if prog:
        m = re.search(r"nodes +(\d+) open +(\d+) lb (\S+) ub (\S+)", prog[-1]); r["nodes"], r["open"], r["lb"], r["ub"] = int(m.group(1)), int(m.group(2)), m.group(3), m.group(4)
    r["restarts"] = sum(1 for l in L if re.search(r"MIP: restart(ing)?[: ]", l) and "check" not in l)
    r["restart_lines"] = [l[:160] for l in L if re.search(r"restart", l, re.I) and ("restarting" in l or "restart:" in l)][:5]
    for l in L:
        m = re.search(r"MIP: root heuristic (.+?): (.+?) \(([0-9.]+)s\)$", l)
        if m: r["heur"].setdefault(m.group(1), []).append((m.group(2)[:40], float(m.group(3))))
        m = re.search(r"MIP: new incumbent " + NUM + r" at node (\d+) \(([0-9.]+)s\) \[(.+?)\]", l)
        if m: r["inc"].append((float(m.group(3)), float(m.group(1)), m.group(4)))
    r["earlyfj"] = [l[5:260] for l in L if "early FJ/Local-MIP" in l and "FP stage" not in l]
    r["lmip_viol"] = [int(x) for l in L for x in re.findall(r"least violated rows (\d+)", l)]
    r["ls_viol"] = [l.split("least violation")[1].strip()[:40] for l in L if "local search: least violation" in l]
    r["repair"] = [l[5:200] for l in L if "  repair:" in l]
    r["dives"] = sum(1 for l in L if "dive ran out of budget" in l or re.search(r"dive.*(infeasible|depth)", l))
    r["rens"] = [l[5:200] for l in L if "RENS: fixing rate" in l or "no-incumbent RENS" in l or "parallel sub-MIP (RENS" in l]
    r["alns"] = [l[:300] for l in L if l.startswith("ALNS-CP summary")]
    r["alnsncp"] = {}
    for l in L:
        m = re.search(r"ALNS-CP tid \d+ (\w+) d \S+ -> \S+ relaxed \d+/\d+ (\w+)", l)
        if m: r["alnsncp"].setdefault(m.group(1), {}).setdefault(m.group(2), 0); r["alnsncp"][m.group(1)][m.group(2)] += 1
    lcg = [l for l in L if "MIP: LCGBANK: q" in l]
    r["lcgbank_n"] = len(lcg); r["lcgbank_last"] = lcg[-1][-90:] if lcg else None
    r["lcg_other"] = [l[:200] for l in L if re.search(r"\bLCG\b", l) and "LCGBANK" not in l and "LCGGAP" not in l][:6]
    r["fp"] = [l[5:200] for l in L if "feasibility pump" in l][:3]
    r["ipm"] = [l[5:220] for l in L if re.search(r"interior point|IPM|crossover|concurrent", l, re.I)][:8]
    r["subfix"] = [l[5:200] for l in L if "SUBFIX summary" in l]
    r["lp_first_stop"] = [l[5:200] for l in L if "LP probing: the first LP stopped" in l or "LP probing: root LP" in l][:2]
    r["presolve_rows"] = [l[5:200] for l in L if "MIP: presolve: rows" in l][:1]
    r["lines"] = len(L)
    return r
out = {}
for f in sorted((D / "logs").glob("*.log.gz")):
    p = f.name.rsplit("_t", 1)[0]; out[p] = parse(f)
json.dump(out, open(D / "parse.json", "w"), indent=1, ensure_ascii=False)
def seg(a, b):
    return None if a is None or b is None else round(b - a, 1)
print("| 問題 | T | 前処理 | 根の LP | 根のカット | 根の解探し | 根の残り | 木 | 止まった段 | ノード | 根の LP の反復 |")
print("|---|---|---:|---:|---:|---:|---:|---:|---|---:|---:|")
for p, r in out.items():
    T = r["file"].rsplit("_t", 1)[1].split(".")[0]
    marks = [("前処理", -r["off"], r["t_pre"]), ("根の LP", r["t_pre"], r["t_rootlp"]), ("根のカット", r["t_rootlp"], r["t_cuts"]), ("根の解探し", r["t_cuts"], r["t_heur"]), ("根の残り", r["t_heur"], r["t_tree"]), ("木", r["t_tree"], r["t_end"])]
    cells = []; stop = None; prev = -r["off"]
    for name, a, b in marks:
        if stop: cells.append("—"); continue
        if b is None:
            cells.append(f"{r['t_end'] - prev:.0f}+" if r["t_end"] is not None else "?"); stop = name; continue
        cells.append(f"{b - a:.0f}"); prev = b
    print(f"| {p} | {T} | " + " | ".join(cells) + f" | {stop or '木'} | {r.get('nodes', '—')} | {r['rootlp_iters']} |")
print("\n## 解探しの部品 (問題ごと)\n")
for p, r in out.items():
    print(f"### {p} ({r['file']})")
    for l in r["earlyfj"]: print("- 早い FJ/Local-MIP:", l)
    if r["lmip_viol"]: print("- Local-MIP の違反の行の最少:", min(r["lmip_viol"]), "(各回", r["lmip_viol"][:6], ")")
    if r["ls_viol"]: print("- 根の local search の違反の最少:", r["ls_viol"])
    for l in r["repair"]: print("- repair:", l)
    h = "・".join(f"{k} {'/'.join(x[0] for x in v)} ({sum(x[1] for x in v):.1f}s)" for k, v in r["heur"].items())
    print("- 根の発見法:", h)
    for l in r["rens"]: print("- RENS:", l)
    for l in r["fp"]: print("- FP:", l)
    print("- ALNS-CP:", r["alnsncp"], "|", *(x[:220] for x in r["alns"]))
    print("- LCGBANK:", r["lcgbank_n"], "回、最後:", r["lcgbank_last"])
    for l in r["lcg_other"]: print("- LCG:", l)
    for l in r["subfix"]: print("- SUBFIX:", l)
    for l in r["ipm"]: print("- LP:", l)
    for l in r["lp_first_stop"]: print("- LP probing:", l)
    print("- 暫定解:", r["inc"][:5], "| 終わり: nodes", r.get("nodes"), "open", r.get("open"), "lb", r.get("lb"), "ub", r.get("ub"), "| 再スタート", r["restarts"], r["restart_lines"][:2], "| 注", r["notes"])
    print()
