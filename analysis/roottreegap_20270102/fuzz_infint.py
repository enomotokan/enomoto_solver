"""上下限のない整数列と、目的で抑えられる連続列の小さな問題を作り、HiGHS と突き合わせる (ENOMOTO_MIP_INFTIGHT の確かめ用): python3 fuzz_infint.py 問題数 [開始seed]。
形 (種 % 4): 0 最大のずれの最小化 (supportcase42 の形: z 1 本)、1 ずれの和の最小化 (費用つきの連続列が多い)、2 0 と 1 の混ぜもの + 0-1 列の大 M、3 整数列にも費用。"""
import os, random, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../scripts")); from mip_fuzz_infcont import highs, ours
inf = float("inf")
def gen(s):
    r = random.Random(s); k = s % 4; n = r.randint(2, 5); m = r.randint(3, 8); C, R = [], []  # 列 (下, 上, 費用, 整数)、行 (項, 下, 上)
    for j in range(n): C.append([-inf if r.random() < .8 else -r.randint(0, 9), inf if r.random() < .8 else r.randint(0, 9), r.choice([-1, 1]) * r.randint(0, 3) / 20 if k == 3 else 0, 1])
    z = None
    if k in (0, 2): z = len(C); C.append([0 if r.random() < .5 else -inf, inf, 1, 0])
    for i in range(m):
        t = [(j, r.choice([1, -1]) * r.choice([1, 1, r.randint(1, 9), r.randint(1, 99) / 10])) for j in r.sample(range(n), r.randint(1, n))]; b = r.randint(-300, 300) / 10
        if k in (1, 3) or (k == 2 and r.random() < .5): d = len(C); C.append([0, inf, r.randint(1, 5) if k != 2 else 0.3, 0])
        else: d = z
        g = []
        if k == 2 and r.random() < .5: y = len(C); C.append([0, 1, r.randint(0, 30) / 10, 1]); g = [(y, -60.0)]
        R += [(t + [(d, -1.0)] + g, -inf, b), ([(j, -a) for j, a in t] + [(d, -1.0)] + g, -inf, -b)]
    # どの整数列も 1 列の行でずれに入れて、目的で抑えられるようにする
    for j in range(n):
        d = z
        if d is None: d = len(C); C.append([0, inf, 1, 0])
        b = r.randint(-20, 20); w = r.choice([1.0, 0.5]); R += [([(j, w), (d, -1.0)], -inf, b + .3), ([(j, -w), (d, -1.0)], -inf, .4 - b)]
    return [c[0] for c in C], [c[1] for c in C], [c[2] for c in C], [bool(c[3]) for c in C], R
if __name__ == "__main__":
    N = int(sys.argv[1]); s0 = int(sys.argv[2]) if len(sys.argv) > 2 else 0; bad = ref = 0; st = {}; t0 = time.time()
    for s in range(s0, s0 + N):
        lp = gen(s); o, h = ours(lp), highs(lp); st[h[0]] = st.get(h[0], 0) + 1; same = lambda h: h[0] == o[0] and (o[0] != "optimal" or abs(h[1] - o[1]) <= 1e-6 * (1 + abs(h[1])))
        if same(h): continue
        h2 = highs(lp, True); r = same(h2); ref += r; bad += not r; print("REF" if r else "BAD", s, "形", s % 4, "highs", *h, "strict", *h2, "ours", *o, flush=True)
    print(f"bad {bad} ref {ref} of {N} {st} time {time.time() - t0:.1f}")
