"""3.2・3.3 節: python roles.py [結果の jsonl] → 4T の役割ごとの秒
LCG の番の秒 (そのうち葉の LP)、木のスレッドの 準備 (ready)・待ち (idle)・眠り (sleep)・終わりの待ち (tail) の合計と、解探し役 (最若番以外で sleep が大きい) の働き。"""
import gzip, json, re, sys
from phases import R, D, split
print("| 問題 | 種 | 秒 | 木 秒 | LCG 秒 | うち葉の LP | 葉の LP 本数 | 木のスレッドの準備 (最大) | 待ち idle 計 | sleep 計 | tail 計 | lns 計 | 同期 計 | g_dup | ノード (スレッドごと) |\n" + "|---" * 15 + "|")
for k in R:
    if k[1] != "4": continue
    o, r = split(k); lcg = lf = n = dup = 0; T = []
    for l in gzip.open(D / f"out/logs/{k[0]}_t{k[1]}_s{k[2]}.log.gz", "rt", errors="replace"):
        if 'LCGTHREAD: {"' in l:
            g = lambda x: float((re.search(rf'"{x}": ([0-9.e+-]+)', l) or [0, 0])[1])
            lcg += g("lcg_secs"); lf += g("leaf_lp_secs"); n += int(g("leaf_lps")); dup += int(g("g_dup"))
        m = re.search(r"tid (\d) ready ([0-9.]+)s first ([0-9.]+)s end ([0-9.]+)s idle ([0-9.]+)s \(\d+ waits, lock [0-9.]+s sleep ([0-9.]+)s.*?lns ([0-9.]+)s tail ([0-9.]+)s sync ([0-9.]+)s nodes (\d+)", l)
        if m: T.append([float(x) for x in m.groups()])
    f = lambda i: sum(t[i] for t in T)
    print(f"| {k[0][:24]} | {k[2]} | {r['time']:.0f} | {o['木'][0]:.0f} | {lcg:.0f} | {lf:.0f} | {n} | {max([t[1] for t in T] or [0]):.1f} | {f(4):.1f} | {f(5):.1f} | {f(7):.1f} | {f(6):.1f} | {f(8):.1f} | {dup} | {'/'.join(str(int(t[9])) for t in T)} |")
