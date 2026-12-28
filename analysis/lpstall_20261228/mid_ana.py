"""mid.sh のログの集計。カットの周回の終わりは実時間 (「cut round N: k cuts …(秒)」の行。CUTFLAT の行の秒は手間なので使わない)。
python3 mid_ana.py [ログの名の始まり (既定 mid_)]"""
import glob, gzip, json, re, sys
for f in sorted(glob.glob(f"logs/{sys.argv[1] if len(sys.argv) > 1 else 'mid_'}*.log.gz")):
    try: t = gzip.open(f, "rt", errors="replace").read()
    except EOFError: continue
    if not t: continue
    c = re.findall(r"cut round \d+: \d+ cuts .*\(([\d.]+)s\)$", t, re.M); o = re.findall(r"cut loop done.*obj (\S+) -> (\S+)", t)
    r = [json.loads(l) for l in t.split("\n") if l.startswith('{"status"')]
    sw = re.findall(r"^LPSCALE_MID: (.*)$", t, re.M); rt = [float(x) for x in re.findall(r"^LPRETRY .*first secs ([\d.]+)", t, re.M)]
    print(f[9:-7], "| カットの終わり", c[-1] if c else "-", "秒", o[0][1] if o else "-", "| 全体", *(f"{q['time']:.1f} 秒 界 {q['bound']} 解 {q['objective']}" for q in r), f"| 捨て {len(rt)} 回 {sum(rt):.1f} 秒 | 途中の切り替え {len(sw)}", sw[:1])
