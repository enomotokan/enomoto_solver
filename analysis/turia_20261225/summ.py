"""turia の当方の走 (res*.jsonl) を、再スタートの前・後の根・木の秒に分けて 1 行ずつ出す。python3 summ.py"""
import glob, gzip, json, re
from pathlib import Path
D = Path(__file__).resolve().parent; L = D.parent / "dynparam_20261223/logs"
for f in sorted(D.glob("res*.jsonl")):
    for r in map(json.loads, open(f)):
        if r["solver"] != "ours" or "turia" not in r["problem"]: continue
        q, th = r["result"], r["threads"]
        t = gzip.open(L / f"{r['tag']}_{r['problem']}_s{r['seed']}{'' if th == 1 else '_t' + str(th)}_ours.log.gz", "rt").read()
        rs = [(int(a), float(b)) for a, b in re.findall(r"MIP: restart \d+ \((\d+) of .*?\(([\d.]+)s\)", t)]
        cl = [(int(a), float(b), float(c)) for a, b, c in re.findall(r"cut loop done: (\d+) cuts added.*?obj ([\d.e]+) -> ([\d.e]+)", t)]
        nd = [(float(a), int(b), float(c)) for a, b, c in re.findall(r"MIP: +([\d.]+)s nodes +(\d+) .*?sb_secs ([\d.]+)", t)]
        print(f"{r['tag']:12} t{th} s{r['seed']} {q['status']:8} {q['time']:6.1f} 秒 {q['nodes']:5} ノード | 再スタート {rs} | カット {[(a, round(b, 2), round(c, 2)) for a, b, c in cl]} | 木の始め {nd[0][0] if nd else '-'} 終わり {nd[-1][0] if nd else '-'} 強分枝 {nd[-1][2] if nd else '-'}")
