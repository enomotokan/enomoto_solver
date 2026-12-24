"""1 問の種ごとの手間の比と 95% 区間。python3 tt_s6.py <問題> <基準の札> <種の始め> <種の終わり> <札…>"""
import gzip, math, re, sys
p, b, s0, s1 = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
def tk(t, s): return int(re.findall(r"^MIP: TICKS cpu \S+ total (\d+)", gzip.open(f"logs/{t}_{p}_s{s}.log.gz", "rt").read(), re.M)[-1])
for t in sys.argv[5:]:
    r = [tk(t, s) / tk(b, s) for s in range(s0, s1 + 1)]; L = [math.log(x) for x in r]; k = len(L); m = sum(L) / k
    se = (sum((x - m) ** 2 for x in L) / k / (k - 1)) ** .5
    print(t, k, round(math.exp(m), 3), [round(math.exp(m + z * se), 3) for z in (-2.1, 2.1)], [round(x, 2) for x in r])
