"""前処理の列挙・下界の動かないカットのラウンド・カットの選び方の比べが、求解の何割を占めるかを過去のログから数える。
使い方: python3 breadth_rep.py <ログの置き場> [名前の末尾]"""
import sys, re, gzip, glob, os
D, suf = sys.argv[1], (sys.argv[2] if len(sys.argv) > 2 else ".log.gz")
rows = []
for f in sorted(glob.glob(f"{D}/*{suf}")):
    p = os.path.basename(f)[:-len(suf)]
    enum = flat = probe = 0.0; last = 0.0; po = None; pt = None; nflat = 0; tot = None; ep = 99; ev = 0.0
    for l in gzip.open(f, "rt", errors="replace"):
        m = re.match(r"\[\s*([\d.]+)\]", l)
        if m: last = float(m[1])
        if (m := re.search(r"PRELCG P pass (\d+): .*enumeration ([\d.]+)s", l)):
            # 「so far」は 1 回の P の中の累計なので、パスが進んだら置き換える
            if int(m[1]) > ep: enum -= ev
            ep, ev = int(m[1]), float(m[2]); enum += ev
        elif (m := re.search(r"cut selection probe: .*probe wall ([\d.]+)s", l)): probe += float(m[1])
        elif (m := re.search(r"MIP: cut round (\d+): \d+ cuts .*obj (\S+) \(([\d.]+)s\)", l)):
            o, t = float(m[2]), float(m[3])
            if int(m[1]) > 0 and po is not None and t >= pt and abs(o - po) <= 1e-7 * max(1, abs(o)): flat += t - pt; nflat += 1
            po, pt = o, t
        elif (m := re.search(r"solve_mip ends ([\d.]+)s", l)): tot = float(m[1])
    rows.append((p, tot or last, enum, flat, nflat, probe))
rows = [r for r in rows if r[1] > 0]
J = os.path.join(os.path.dirname(os.path.abspath(__file__)), "../v033_20261226/jobs_t1_s1.json")
P58 = {j[0] for j in __import__("json").load(open(J))}
# 比べの秒が予算 15 秒の 2 倍を越える問題は、同じ手間の走が今は数秒なので、台の止まりが疑わしい (確かめたのは neos-1354092・neos-631710・nursesched-sprint02 の 3 問)
print("問題数", len(rows), "うち P58", sum(r[0] in P58 for r in rows), "| 比べが 30 秒超 (台の止まりの疑い)", [r[0] for r in rows if r[5] > 30])
for k, n in ((2, "列挙"), (3, "動かないラウンド"), (5, "選び方の比べ")):
    for lo in (0, 1):
        s = [r for r in rows if r[k] >= 0.2 * r[1] and r[1] >= lo]
        s10 = [r for r in rows if r[k] >= 0.1 * r[1] and r[1] >= lo]
        print(n, f"求解 {lo} 秒以上: 20%以上 {len(s)} 問、10%以上 {len(s10)} 問 (P58 では 20%以上 {sum(r[0] in P58 for r in s)}、10%以上 {sum(r[0] in P58 for r in s10)})")
    print("   ", [(r[0], round(r[1], 1), round(r[k], 1), r[4]) for r in sorted(s, key=lambda r: -r[k])][:25], " 計", round(sum(r[k] for r in rows), 1), "/", round(sum(r[1] for r in rows)))
