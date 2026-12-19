"""res_mf.jsonl (多前線法の作業領域の比べ: base2 = 今の形、stream、sg = stream + pool_grow) の表。使い方: python mfsumm.py"""
import json, re
from pathlib import Path
HERE = Path(__file__).resolve().parent
rows = [json.loads(l) for l in open(HERE / "res_mf.jsonl")]
def ipm(r):
    log = (HERE / "logs" / f"{r['problem']}_{r['tag']}{r.get('suffix', '')}.log").read_text()
    m = re.findall(r"IPM prof2 setup=([0-9.]+)s IpmProf \{ n_factor: (\d+), t_factor: ([0-9.e-]+), t_factor_first: ([0-9.e-]+)", log)
    it = re.findall(r"IPM end status=\w+ iters=(\d+)", log)
    pool = re.findall(r"pool (\d+) buffers \d+ values \(([0-9]+) MB\)", log)
    return m[-1] if m else None, it[-1] if it else None, pool[0] if pool else None
print("| 問題 | T | 形 | 状態 | 目的値 | 全体 秒 | 反復 | 分解の計 (1 回目) | 最大メモリ MB | 置き場 (本・MB、1 回目の分解の後) |")
print("|---|---|---|---|---|---|---|---|---|---|")
for p in dict.fromkeys(r["problem"] for r in rows):
    for t in ["ours4", "ours1"]:
        for suf in ["_base2", "_stream", "_sg", "_sg1", "_sgf"]:
            for r in rows:
                if r["problem"] == p and r["tag"] == t and r.get("suffix") == suf:
                    f, it, pool = ipm(r)
                    print(f"| {p} | {t[4:]} | {suf[1:]} | {r['status']} | {r['obj']} | {r['t']:.1f} | {it} | {float(f[2]):.1f} ({float(f[3]):.2f}) | {r['maxrss_mb']} | {pool[0] + '・' + pool[1] if pool else '-'} |")
