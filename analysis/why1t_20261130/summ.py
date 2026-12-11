"""why1t の表: 回ごとの秒・ノード・ticks (機械によらない手間)・ticks/ノード・分担 (機械)・再スタート・最適値の見つかった時刻。
使い方: python summ.py LOGDIR (logs_s*.tar.gz を展開したディレクトリ) > summ.txt"""
import collections, glob, gzip, json, re, sys
from pathlib import Path
from paths import table
D = Path(__file__).resolve().parent
L = Path(sys.argv[1])
rows = {}
for f in sorted(D.glob("res_s*.jsonl")):
    k = f.stem[-1]
    for l in f.read_text().splitlines():
        r = json.loads(l); rows[(r["problem"], r["cfg"], r["seed"])] = (k, r["result"])
for p in ("swath3", "pg5_34"):
    print(f"## {p}")
    print("cfg  seed share status    sec   nodes  ticks  mtk/node  tree-restarts (node/newly)      opt@(tick-less s)  probe-s")
    for c in ["def", "R", "T", "L", "RT", "RL", "TL", "RTL"]:
        for s in (1, 2, 3):
            if (p, c, s) not in rows:
                continue
            k, r = rows[(p, c, s)]
            lg = L / f"{p}_{c}_s{s}.log.gz"
            txt = gzip.open(lg, "rt", errors="replace").read()
            tk = float(re.findall(r"MIP: TICKS cpu (\S+)", txt)[-1])
            pr = re.search(r"MIP: probing: \d+ of \d+ binaries probed \(1 passes\).*?\((\S+)s, cpu", txt)
            t = table(lg)
            print(f"{c:4s} {s:4d} {k:5s} {r['status'][:8]:8s} {r['time']:6.1f} {r['nodes']:6d} {tk:6.0f} {1e3*tk/r['nodes']:8.2f}  {','.join(t['tree']) or '-':30s} {('%.1f' % t['t_opt']) if t['t_opt'] else '-':>8s}  {pr[1] if pr else '-'}")
    print()
