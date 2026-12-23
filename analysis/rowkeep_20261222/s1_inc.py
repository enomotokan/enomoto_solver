"""段 1 の解けた回で、ノード数を「最後の暫定解 (最適解) が見つかるまで」と「見つかってから証明まで」に分ける
(標準エラーの MIP: new incumbent ... at node N の最後の行のノード番号。外側の求解だけ。4T の他スレッドの解は "other thread")。
python analysis/rowkeep_20261222/s1_inc.py [結果] [ログの置き場]"""
import gzip, json, math, re, sys
from pathlib import Path
D = Path(__file__).resolve().parent
RES = Path(sys.argv[1]) if len(sys.argv) > 1 else D / "res_s1_GGo5.jsonl"
LOG = Path(sys.argv[2]) if len(sys.argv) > 2 else D / "logs_s1"
ARMS = ["off", "rk", "rkc", "rkrc", "rkrcx"]
R = {}
for l in RES.read_text().splitlines():
    if l.strip():
        e = json.loads(l); R[(e["problem"], e["cfg"][:-3], e["seed"])] = e["result"]
probs = list(dict.fromkeys(p for p, _, _ in R))
g = lambda v: math.exp(sum(math.log(max(x, 1)) for x in v) / len(v))
print("| 問題 | " + " | ".join(f"{a} 見つかるまで / 後" for a in ARMS) + " |")
print("|---|" + "---|" * len(ARMS))
for p in probs:
    cells = []
    for a in ARMS:
        pre, post = [], []
        for s in (1, 2, 3):
            r = R.get((p, a, s))
            f = LOG / f"{p}_{a}_t1_s{s}.log.gz"
            if r is None or r["status"] != "optimal" or not f.exists(): continue
            inc = [int(m[1]) for l in gzip.open(f, "rt") if (m := re.match(r"MIP: new incumbent \S+ at node (\d+)", l))]
            n0 = inc[-1] if inc else 0
            pre.append(n0); post.append(max(r["nodes"] - n0, 0))
        cells.append(f"{g(pre):.0f} / {g(post):.0f} ({len(pre)})" if pre else "-")
    print(f"| {p} | " + " | ".join(cells) + " |")
