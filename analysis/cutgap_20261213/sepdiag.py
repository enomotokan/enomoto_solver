"""cutgap 2 節: 当方の根の詳しいログ (SG_DIAG=1、logs/<p>_ours.log.gz) から分離器ごとの内訳とラウンドの数を抜き、HiGHS の根の行 (res.jsonl の rows0) と並べる。

使い方: python sepdiag.py <logs のディレクトリ> [res.jsonl]
出力: sepdiag.json (問題ごと) と、標準出力の表。
"""
import gzip, json, re, sys, os, glob
here = os.path.dirname(os.path.abspath(__file__))
LOGS = sys.argv[1] if len(sys.argv) > 1 else os.path.join(here, "logs")
RES = sys.argv[2] if len(sys.argv) > 2 else os.path.join(here, "res.jsonl")
hig = {}
for l in open(RES):
    r = json.loads(l)
    if r["arm"] == "highs": hig[r["problem"]] = r
rx_round = re.compile(r"MIP: cut round (\d+): (\d+) cuts \(of (\d+), sep ([\d.]+)s, LP (\d+) iters\).*obj ([-\d.e+]+) \(([\d.]+)s\)")
rx_sep = re.compile(r"SEPLEARN root restarts (\d+) root (\S+)\s+calls (\d+) cands (\d+) chosen (\d+) act1 (\d+) gain (\S+) \(([\d.]+)%\)")
rx_done = re.compile(r"MIP: cut loop done: (\d+) cuts added, (\d+) in LP.*obj ([-\d.e+]+) -> ([-\d.e+]+)")
out = {}
for f in sorted(glob.glob(os.path.join(LOGS, "*_ours.log.gz"))):
    p = os.path.basename(f)[:-len("_ours.log.gz")]
    txt = gzip.open(f, "rt", errors="replace").read()
    lines = txt.splitlines()
    rounds = [m.groups() for m in map(rx_round.search, lines) if m]
    seps = {}
    for m in map(rx_sep.search, lines):
        if not m: continue
        rs, name, calls, cands, chosen, act1, gain, pct = m.groups()
        seps[name] = dict(restarts=int(rs), calls=int(calls), cands=int(cands), chosen=int(chosen), gain_pct=float(pct))  # 最後の表 (再スタートの後) を残す
    dones = [m.groups() for m in map(rx_done.search, lines) if m]
    comp = next((l for l in lines if l.startswith("Components:")), None)
    # ループの終わりの理由の手がかり: 最後のラウンドの後ろ、"cut loop done" の前にある行
    stop = []
    idx = [i for i, l in enumerate(lines) if l.startswith("MIP: cut loop done")]
    if idx:
        j = idx[-1]; k = j - 1
        while k > 0 and not rx_round.search(lines[k]): k -= 1
        stop = [l[:200] for l in lines[k + 1:j] if not l.startswith(("SEPLEARN", "SEPEFF", "SEP ", "MIP: OBJPROBE", "MIP: ROOTRESTART2", "MIP: mpsep:", "MIP: ROOTLCG"))]
    cap = [l for l in lines if "root cut time cap check" in l]
    # 止まった理由 (根の最後のカットのループ)
    seff = [l for l in lines if l.startswith("SEPEFF face")]
    stall_n = int(re.search(r"stall (\d+)", seff[-1]).group(1)) if seff else None
    why = []
    if any("removed the cuts" in l and "TimeLimit" in l for l in lines): why.append("カットの LP が時間切れ")
    if any("removed the cuts" in l and "IterationLimit" in l for l in lines): why.append("カットの LP の反復の打ち切り (段階 A)")
    if any("root cut time cap check" in l and "-> stop" in l for l in lines): why.append("根のカットの時間の上限")
    if any("LP bound unchanged for" in l for l in lines): why.append("整数の目的で下界が 5 回動かない")
    if any("early restart" in l and "leaving the cut loop" in l for l in lines): why.append("早い再スタートでループを出る")
    if any("phase 2" in l and "round limit" in l for l in lines): why.append("ラウンドの上限 25 → 第 2 段階")
    if stall_n is not None and stall_n >= 10: why.append(f"停滞 (相対変化 1e-4、stall {stall_n})")
    if any(l.startswith("MIP: STAGEEFF r: stop") for l in lines): why.append("STAGEEFF (段の伸び ÷ 時間)")
    h = hig.get(p, {})
    rows0 = h.get("rows0") or []
    inlp = [x[2] for x in rows0[:-1]]  # 最後の行 (止めた後のまとめの行) は除く
    out[p] = dict(rounds=len(rounds), cuts_per_round=[int(r[1]) for r in rounds], cands_per_round=[int(r[2]) for r in rounds],
                  root_time=float(rounds[-1][6]) if rounds else None, seps=seps, loops=dones, components=comp, stop_hint=stop,
                  cap_line=cap[-1][:160] if cap else None, why=why, restarts=sum(1 for l in lines if l.startswith("Restart ")),
                  highs_inlp_max=max(inlp) if inlp else None, highs_cuts_last=rows0[-1][1] if rows0 else None, highs_rows=len(rows0))
json.dump(out, open(os.path.join(here, "sepdiag.json"), "w"), indent=1)
for p, d in out.items():
    top = sorted(d["seps"].items(), key=lambda kv: -kv[1]["gain_pct"])[:3]
    tops = ", ".join(f"{k} {v['gain_pct']:.0f}% ({v['chosen']}/{v['cands']})" for k, v in top if v["gain_pct"] > 0)
    cpr = d["cuts_per_round"]
    print(f"{p:26s} 回 {d['rounds']:3d} 本/回 {min(cpr) if cpr else '-'}-{max(cpr) if cpr else '-'} 再始 {d['restarts']} | HiGHS InLp 最大 {d['highs_inlp_max']} 累計 {d['highs_cuts_last']} | {tops} | {'; '.join(d['why'])}")
