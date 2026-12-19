"""既存の計測 (symdef、種 1〜3) から見た種による揺れ: G_row が G より大きい問題 (前処理の後、summ_c64.txt の 16 問) とほかの問題で、
問題ごとの時間の対数の標準偏差 (時間切れは 60 秒、どの種も 1 秒未満の問題は除く) を比べる。python spread.py"""
import glob, json, math, statistics as stt
from pathlib import Path
D = Path(__file__).resolve().parent
big = {"10teams", "air03", "beavma", "binkar10_1", "blp-ar98", "dcmulti", "eil33-2", "h80x6320d", "khb05250", "mas74", "mas76", "mik-250-20-75-4", "misc07", "mzzv42z", "neos-860300", "qnet1"}
rows = [json.loads(l) for f in glob.glob(str(D.parent / "symdef_20261209/res_s*.jsonl")) for l in open(f)]
for th in (1, 4):
    d = {}
    for r in rows:
        if r["threads"] != th or r["tl"] != 60 or r["tag"] != "def":
            continue
        res = r["result"]
        d.setdefault(r["problem"], []).append(60.0 if res.get("status") not in ("optimal", "infeasible") else max(res["time"], 0.05))
    s = {p: (stt.pstdev([math.log(x) for x in v]), max(v) / min(v)) for p, v in d.items() if len(v) == 3 and max(v) >= 1.0}
    a = [v[0] for p, v in s.items() if p in big]
    b = [v[0] for p, v in s.items() if p not in big]
    print(f"{th}T 既定 種 1〜3: log 時間の標準偏差の中央値 G_row>G {len(a)} 問 {stt.median(a):.3f} / ほか {len(b)} 問 {stt.median(b):.3f}; 平均 {stt.mean(a):.3f} / {stt.mean(b):.3f}")
    print("   ", ", ".join(f"{p} {s[p][0]:.2f} ({s[p][1]:.1f}x)" for p in sorted(s, key=lambda p: -s[p][0]) if p in big))
