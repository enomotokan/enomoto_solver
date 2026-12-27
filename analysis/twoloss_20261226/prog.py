"""木の進み方: 全体の秒の 25・50・75% の時点のノード数・下界の残り・調べ終えた割合。当方は進みの行と LCGBANK (閉じた重み、途中の行があれば)、HiGHS は画面の行 (Expl.%)。python3 prog.py"""
import gzip, re
OPT = {"tr12-30": 130596, "unitcal_7": 19635558.244}
for p, o in OPT.items():
    for s in (1, 2):
        T = gzip.open(f"logs/hs_{p}_s{s}.log.gz", "rt").read(); E = []
        for l in T.splitlines():
            m = re.match(r"^ *([A-Za-z] )? *(\d+) +(\d+) +(\d+) +([\d.]+)% +(\S+) .* ([\d.]+)s$", l)
            if m: E.append((float(m[7]), int(m[2]), float(m[5]), o - float(m[6]) if m[6] not in ("-inf",) else 0))
        U = [(float(m[0]), int(m[1]), o - float(m[2])) for m in re.findall(r"([\d.]+)s nodes +(\d+) open +\d+ lb (\S+) ub", gzip.open(f"logs/ser_{p}_t1_s{s}.log.gz", "rt").read()) if m[2] != "inf"]
        W = re.findall(r"([\d.]+) MIP: LCGBANK node: .*?closed (\d+) weight (\S+)", gzip.open(f"logs/ser_{p}_t1_s{s}.log.gz", "rt").read())
        for n, X in (("HiGHS", E), ("当方", U)):
            end = X[-1][0]; print(p, s, n, f"終わり {end:.0f}s", [min(X, key=lambda e: abs(e[0] - end * q)) for q in (.25, .5, .75)], "重みの行" if n == "当方" else "", len(W) if n == "当方" else "")
