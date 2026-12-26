"""案 (README 5 節) の判定に使う値を今の既定のログから数える (後から見ただけで、切り替えて走らせてはいない)。python3 judge.py
2 段目の 26〜30 周: 効いた割合 = tight ÷ 足した本数 (IBYLD)、行 = 30 周の LP の行 ÷ 25 周の行、1 周の経過秒 ÷ 21〜25 周の 1 周の経過秒、
手間あたりの伸び (目的値の伸び ÷ 経過秒) の、21〜25 周に対する比。"""
import gzip, re
P = ["nexp-150-20-8-5","neos-4387871-tavua","lotsize","dws008-01","n5-3","app1-1","a1c1s1","b1c1s1","b2c1s1","beasleyC1"]
print("| 問題 | 種 | 足した/周 | 効いた % | 行の比 | 1 周の秒の比 | 手間あたりの伸びの比 |\n|---|---|---|---|---|---|---|")
for p in P:
    for s in (1, 2, 3):
        O, A, L = {}, {}, -1
        for l in gzip.open(f"logs/def_{p}_s{s}_ours.log.gz", "rt", errors="replace"):
            q = re.match(r"MIP: cut round (\d+): \d+ cuts .*?LP rows (\d+) .*?obj (\S+) \(([\d.]+)s\)", l)
            if q:
                if int(q[1]) < L: break
                L = int(q[1]); O[L] = (float(q[3]), int(q[2]), float(q[4]))
            q = re.match(r"MIP: IBYLD round (\d+): .*others added (\d+) tight (\d+)", l)
            if q: A.setdefault(int(q[1]), (int(q[2]), int(q[3])))
        if not all(k in O for k in (20, 25, 30)): print(f"| {p} | {s} | 周が足りない ({L}) | | | | |"); continue
        a = [A[k] for k in range(27, 32) if k in A]; n = sum(x[0] for x in a); t = sum(x[1] for x in a)
        w1 = O[25][2] - O[20][2]; w2 = O[30][2] - O[25][2]; g1 = O[25][0] - O[20][0]; g2 = O[30][0] - O[25][0]
        print(f"| {p} | {s} | {n/max(1,len(a)):.0f} | {100*t/max(1,n):.1f} | {O[30][1]/O[25][1]:.2f} | {w2/max(w1,.01):.1f} | {(g2/max(w2,.01))/max(1e-9,g1/max(w1,.01)):.2f} |")
