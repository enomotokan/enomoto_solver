"""再スタートした後の根 1 回の内訳 (秒): python3 reroot.py。段ごとに時計が 0 に戻る。前 = 根の LP を解き始めるまで、LP、カット = カットのループの終わりまで、後 = 再スタートか木の始まりまで。
HiGHS は「restarting」の行から次の「restarting」か終わりまでの秒 (木に入った分も含む)。"""
import gzip, re
rd = lambda f: gzip.open(f"logs/{f}.log.gz", "rt", errors="replace").read()
print("| ログ | 段ごとの根 (前 / LP / カット / 後 = 計) |\n|---|---|")
for f in ("rr0_neos-860300_s1", "rr0_neos-860300_s2", "a_neos-4413714-turia_s1", "b_neos-4413714-turia_s2", "rr0_neos-911970_s1", "rr0_neos-911970_s2", "rr0_unitcal_7_s1", "rr0_unitcal_7_s2"):
    L = [l for l in rd(f + "_ours").splitlines() if "sub-MIP" not in l]
    o, a, b, c = [], None, None, None
    for l in L:
        if m := re.match(r"MIP: solving the root LP \(([\d.]+)s\)", l): a, b, c = float(m[1]), None, None
        elif (m := re.match(r"MIP: root LP \S+ \(\d+ iters, ([\d.]+)s\)", l)) and b is None: b = c = float(m[1])
        elif m := re.match(r"MIP: cut round \d+: \d+ cuts .*\(([\d.]+)s\)$", l): c = float(m[1])
        else:
            m = re.match(r"MIP: restart \d+ \(.*\(([\d.]+)s\)$", l) or re.match(r"TRSTAT: tree start outer \S+ solve ([\d.]+)", l)
            if m and a is not None and b is not None:
                e = float(m[1]); o.append(f"{a:.1f} / {b-a:.1f} / {c-b:.1f} / {e-c:.1f} = {e:.1f}{' (木へ)' if 'tree' in l else ''}"); a = None
    print(f"| {f} | {'<br>'.join(o)} |")
print("\n| HiGHS | 再スタートの時刻と間 |\n|---|---|")
for f in ("a_neos-860300_s1", "b_neos-860300_s2", "a_neos-4413714-turia_s1", "b_neos-4413714-turia_s2", "a_neos-911970_s1", "b_neos-911970_s2"):
    t, r = 0.0, []
    for l in rd(f + "_highs").splitlines():
        if m := re.search(r" ([\d.]+)s$", l): t = float(m[1])
        if "restarting" in l: r.append(t)
    print(f"| {f} | {r}、終わり {t} |")
