"""restartredo のログ (logs/<組>/<問題>.log.gz、行頭に始めからの秒) を、再スタートの回ごとの段に分ける。
python3 parse.py <組> → parse_<組>.json と標準出力の表。

回 k の段 (外側の時計、秒):
- pre  : 回の始め (k=0 は 0、k≥1 は「MIP: restart k (」の行) から「SHRINK presolve end: restart k」まで。
- lp   : そこから「SHRINK root LP end: restart k」まで。
- cut  : そこから最初の「cut loop done」まで。
- heur : そこから「after root heuristics」まで。
- rest : そこから木の始め (「TRSTAT: tree start」) か次の再スタートまで (根の後の判定・強分岐の用意など)。
- tree : 木の始めから次の再スタート (または終わり) まで。
回 k の根 = pre + lp + cut + heur + rest。

得:
- 再スタートの理由: 「restart k (N of M integer columns newly fixed」の N (前の回の終わりに新たに固定された整数列)。木の再スタートかどうか (TREE restart の行)。
- 界: 回 k の根の終わりの界 (cut loop done の「-> b」) と、回 k の始めまでの最良の界 (前の回の根の界・前の回の木の TRSTAT の lb の最大)。
- 解: 回 k の根の始めの暫定解 (SHRINK presolve end の incumbent) と根の終わり (after root heuristics の incumbent)。
- 固定: 回 k の前処理の後の固定の数 (SHRINK presolve end の fixed integer columns)。"""
import gzip, json, re, sys
from pathlib import Path
D = Path(__file__).resolve().parent
SET = sys.argv[1]
RES = {r["problem"]: r for r in map(json.loads, open(D / f"res_{SET}.jsonl"))}
def num(s):
    s = s.strip(",")
    if s.startswith("Some(") and s.endswith(")"): s = s[5:-1]
    return None if s in ("none", "None", "inf", "-inf") else float(s)
T = re.compile(r"^\[\s*([0-9.]+)\] (.*)$")
out = {}
for f in sorted((D / "logs" / SET).glob("*.log.gz")):
    p = f.name[:-7]
    passes = [dict(k=0, t0=0.0)]
    cur = passes[0]; best_lb = -float("inf"); sense = None
    try:
        lines = list(gzip.open(f, "rt", errors="replace"))
    except (EOFError, OSError):
        continue  # 書き込み中のログ
    if p not in RES: continue
    for line in lines:
        m = T.match(line)
        if not m: continue
        t, s = float(m.group(1)), m.group(2)
        if (mm := re.match(r"MIP: restart (\d+) \((\d+) of (\d+) integer columns newly fixed", s)):
            k = int(mm.group(1))
            cur.setdefault("t_end", t)
            cur = dict(k=k, t0=t, newly=int(mm.group(2)), nint=int(mm.group(3)), tree_restart=passes[-1].get("tree_restart_seen", False))
            passes.append(cur); continue
        if "MIP: TREE restart:" in s: cur["tree_restart_seen"] = True; continue
        if (mm := re.match(r"MIP: SHRINK presolve end: restart (\d+), t [0-9.]+s, incumbent (\S+), fixed integer columns (\d+), free columns (\d+)", s)):
            if "t_pre" not in cur: cur.update(t_pre=t, inc0=num(mm.group(2).rstrip(",")), fixed=int(mm.group(3)), free=int(mm.group(4)))
            continue
        if s.startswith("MIP: SHRINK root LP end:") and "t_lp" not in cur: cur["t_lp"] = t; continue
        if (mm := re.match(r"MIP: cut loop done: .* obj (\S+) -> (\S+)", s)) and "t_cut" not in cur:
            cur.update(t_cut=t, lp_obj=num(mm.group(1)), root_lb=num(mm.group(2))); continue
        if (mm := re.match(r"MIP: after root heuristics: incumbent (\S+)", s)) and "t_heur" not in cur:
            cur.update(t_heur=t, inc1=num(mm.group(1))); continue
        if (mm := re.match(r"MIP: new incumbent (\S+) at node 0 .*\[(.*)\]$", s)) and "t_lp" in cur and "t_heur" not in cur:
            if mm.group(2) != "tree": cur.setdefault("root_finds", []).append(mm.group(2))
            continue
        if (mm := re.match(r"TRSTAT: tree start .* lb (\S+) ub (\S+)", s)) and "t_tree" not in cur:
            cur.update(t_tree=t, tree_lb0=num(mm.group(1))); continue
        if (mm := re.match(r"TRSTAT: .* lb (\S+) ", s)) and "t_tree" in cur:
            v = num(mm.group(1))
            if v is not None: cur["tree_lb"] = v
    passes[-1].setdefault("t_end", RES.get(p, {}).get("wall") or passes[-1].get("t_heur") or 0)
    # 段の秒
    for q in passes:
        pts = [q["t0"]] + [q.get(x) for x in ("t_pre", "t_lp", "t_cut", "t_heur")]
        seg = {}
        last = q["t0"]
        for name, x in zip(("pre", "lp", "cut", "heur"), ("t_pre", "t_lp", "t_cut", "t_heur")):
            v = q.get(x)
            seg[name] = round(v - last, 2) if v is not None else None
            if v is not None: last = v
        root_end = q.get("t_tree", q["t_end"])
        seg["rest"] = round(root_end - last, 2)
        seg["root"] = round(root_end - q["t0"], 2)
        seg["tree"] = round(q["t_end"] - q["t_tree"], 2) if "t_tree" in q else 0.0
        q["seg"] = seg
    out[p] = dict(result={k: RES.get(p, {}).get("result", {}).get(k) for k in ("status", "objective", "bound", "time", "nodes")}, passes=passes)
# 得のない根のやり直し: 回 k≥1 で、根の界が回の始めまでの最良の界を越えず、根で暫定解も良くならなかった回
def summarize(out):
    tot = dict(problems=0, passes=0, redo_root=0.0, redo_pre=0.0, redo_cut=0.0, redo_heur=0.0, nogain_passes=0, nogain_root=0.0,
               nobound_root=0.0, nobound_cut=0.0, noinc_heur=0.0, total_time=0.0)
    rows = []
    for p, o in out.items():
        ps = o["passes"]
        if len(ps) < 2: continue
        tot["problems"] += 1; tot["total_time"] += o["result"]["time"] or 0
        best = None
        for q in ps:
            s = q["seg"]
            if q["k"] >= 1:
                tot["passes"] += 1
                for a, b in (("redo_root", "root"), ("redo_pre", "pre"), ("redo_cut", "cut"), ("redo_heur", "heur")):
                    tot[a] += s[b] or 0
                lb = q.get("root_lb")
                bound_gain = lb is not None and best is not None and lb > best + 1e-9 * max(1, abs(best))
                i0, i1 = q.get("inc0"), q.get("inc1")
                inc_gain = i1 is not None and (i0 is None or abs(i1 - i0) > 1e-9 * max(1, abs(i0)))
                q["bound_gain"], q["inc_gain"] = bound_gain, inc_gain
                if not bound_gain: tot["nobound_root"] += s["root"]; tot["nobound_cut"] += s["cut"] or 0
                if not inc_gain: tot["noinc_heur"] += s["heur"] or 0
                if not bound_gain and not inc_gain:
                    tot["nogain_passes"] += 1; tot["nogain_root"] += s["root"]
                rows.append((p, q["k"], s["root"], bound_gain, inc_gain, q.get("root_finds", [])))
            cand = [x for x in (q.get("root_lb"), q.get("tree_lb")) if x is not None]
            if cand: best = max(cand) if best is None else max([best] + cand)
    return tot, rows
TOT, ROWS = summarize(out)
json.dump(out, open(D / f"parse_{SET}.json", "w"), ensure_ascii=False, indent=0)
# 表
print("| 問題 | 状態 | 秒 | 回 | 木/根 | 新たな固定 | 前処理 | 根の LP | カット | 発見法 | 残り | 根の計 | 木 | 根の界 (前 → 回) | 暫定解 (始め → 根の終わり) |")
print("|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
for p, o in out.items():
    r = o["result"]
    prev_lb = None
    for q in o["passes"]:
        s = q["seg"]
        lbs = [x for x in (q.get("root_lb"),) if x is not None]
        f = lambda v: "-" if v is None else (f"{v:.6g}")
        kind = "-" if q["k"] == 0 else ("木" if q.get("tree_restart") else "根")
        print(f"| {p} | {r['status']} | {f(r['time'])} | {q['k']} | {kind} | {q.get('newly', '-')} | {f(s['pre'])} | {f(s['lp'])} | {f(s['cut'])} | {f(s['heur'])} | {f(s['rest'])} | {f(s['root'])} | {f(s['tree'])} | {f(prev_lb)} → {f(q.get('root_lb'))} | {f(q.get('inc0'))} → {f(q.get('inc1'))} |")
        cand = [x for x in (q.get("root_lb"), q.get("tree_lb")) if x is not None]
        if cand: prev_lb = max(cand) if prev_lb is None else max([prev_lb] + cand)
print()
print("| 問題 | 回 | 根の秒 | 界の得 | 解の得 | 根で解を見つけた発見法 |")
print("|---|---|---|---|---|---|")
for p, k, r, b, i, fs in ROWS:
    print(f"| {p} | {k} | {r:.2f} | {'有' if b else '無'} | {'有' if i else '無'} | {', '.join(fs) or '-'} |")
print()
print(json.dumps({k: round(v, 2) for k, v in TOT.items()}, ensure_ascii=False))
