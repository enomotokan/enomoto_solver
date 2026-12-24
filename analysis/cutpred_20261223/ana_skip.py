"""証明で省ける検査の数え (DYNCOUNT=skip) のまとめ。python3 ana_skip.py res_skip_*.jsonl > ana_skip.md
割合の分母は LP の秒 (段階 B・打ち切り値ありの反復 + 検査)。省ける = 今の基底解の真の目的値が打ち切り値以下で、正しい下界まで計った検査。
差し引き = 省ける検査の秒 - 正しい下界まで計った検査の全部で目的値を作る秒。時計を保つなら BTRAN は省けないので、その分を除いた値も出す。"""
import json, sys
from collections import Counter
R = [r for f in sys.argv[1:] for r in map(json.loads, open(f)) if r["dyncount"] and r["dyncount"].get("sk_iter_ns")]
print("| 問題 | 検査 % | 近道だけ % (回) | 下界まで計った % (回) | うち越えた % (回) | うち証明できる % (回) | 目的値を作る % | 差し引き % | BTRAN を残す差し引き % | 証明の誤り |\n|---|---|---|---|---|---|---|---|---|---|")
def line(n, d):
    g = lambda k: d.get("sk_" + k, 0); b = g("iter_ns") + g("fast_ns") + g("full_ns"); p = lambda x: f"{100 * x / b:.2f}"
    print(f"| {n} | {p(g('fast_ns') + g('full_ns'))} | {p(g('fast_ns'))} ({g('fast_n')}) | {p(g('full_ns'))} ({g('full_n')}) | {p(g('hit_ns'))} ({g('hit_n')}) | {p(g('prov_ns'))} ({g('prov_n')}) | {p(g('z_ns'))} | {p(g('prov_ns') - g('z_ns'))} | {p(g('prov_ns') - g('prov_btran_ns') - g('z_ns'))} | {g('bad')} |")
T = Counter()
for r in sorted(R, key=lambda r: -r["dyncount"]["sk_iter_ns"]): line(r["problem"], r["dyncount"]); T.update(r["dyncount"])
line(f"**計 ({len(R)} 問)**", T)
