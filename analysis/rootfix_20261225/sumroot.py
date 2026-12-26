"""run_root.py のログの集計: HiGHS は根の区間ごとの固定の出どころ、当方は再スタートの判定ごとの固定の数。"""
import gzip, re, sys
from pathlib import Path
from run_root import U, HARMS, ARMS
L = Path(__file__).resolve().parent / "logs"
def hi(t):
    acc, seg, last = [0] * 4, 0, None
    for l in t.splitlines():
        m = re.match(r"HFIX (\w+): ints (\d+) fixed (\d+) \| redcost (\d+) prop (\d+) \| center (\d+) prop (\d+) \| lb (\S+) ub_limit (\S+)", l)
        if m:
            acc = [a + int(x) for a, x in zip(acc, m.groups()[3:7])]; last = m; end = m[1] == "rootend"
        r = re.search(r"([\d.]+)% inactive integer columns, restarting", l)
        if last and (r or (m and m[1] == "rootend")):
            if r and acc == [0] * 4 and last.group(1) == "rootend": print(f"       → {r[1]}% で再スタート"); continue
            n = int(last[2])  # 固定した列は integral_cols から除かれた後の数
            print(f"     区間{seg}: 残る整数列 {n}、固定 = 被約費用 {acc[0]} + その伝播 {acc[1]} + 中心 {acc[2]} + その伝播 {acc[3]}  下界 {last[8]} 刈り上限 {last[9]}" + (f" → {r[1]}% で再スタート" if r else " (根の終わり)"))
            acc = [0] * 4; seg += 1; 
def our(t):
    for l in t.splitlines():
        if re.search(r"restart check: newly|after root heur|FIXMORE u:|ACFIX=d:|ACFIX=d the|cut loop done|ROOTRESTART2 .*restart (true|false)|SHRINK root LP end|\"status\"", l):
            print("     ", re.sub(r"interior rounding: |ENOMOTO_MIP_HO4_|integer columns", "", l.replace("MIP: ", ""))[:215])
for p in sys.argv[1:] or U:
    for a in [*HARMS, *ARMS]:
        f = L / f"{a}_{p}.log.gz"
        if f.exists():
            print("##", p, a); (hi if a in HARMS else our)(gzip.open(f, "rt").read())
