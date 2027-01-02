"""段 4 の直交表: 16 走の 2 水準 (レゾリューション III、主効果の列 15 本から 14 本)。python3 doe.py → design.json
割り付け: 走の番号 r (0〜15) の 4 ビットと、列の番号 c (1〜15) の AND の 1 の数が奇数なら「入」。走 0 は全部「切」なので、全部の手の入切を逆にする列を乱数で決めて混ぜる。
1T は決定的なので、ある問題で当たらない手の入切だけが違う走は同じ道筋と見なし、1 回だけ回して使い回す (重なりで新しく当たる手は見逃す)。"""
import json, random
L = "ABCDEFGHIJKLMN"; r = random.Random(20270104); cols = r.sample(range(1, 16), 14); flip = [r.randrange(2) for _ in L]
runs = ["".join(a for a, c, f in zip(L, cols, flip) if (bin(k & c).count("1") + f) % 2) for k in range(16)]
for a in L: assert sum(a in x for x in runs) == 8
for a in L:
    for b in L:
        if a < b: assert sum(a in x and b in x for x in runs) == 4
json.dump(runs, open("design.json", "w")); print(runs)
if __name__ == "__main__":
    J = json.load(open("jobs3b.json")); H = json.load(open("hit.json"))["hit"]; P = sorted({j[0] for j in J}); n = [len({"".join(a for a in x if p in H[a]) for x in runs} | {""}) for p in P]
    print("1T の走 (使い回しあり)", 2 * sum(n), "なし", 2 * 17 * len(P), dict(zip(P, n)))
