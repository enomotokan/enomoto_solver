"""3 組以上の形 (`ed`) が当たる問題ごとに、足した行・前処理の後に残った行・非零・根の LP の手間の比: python3 dtab.py res_dtab.jsonl ログの置き場
大きさと手間は、行がいちばん多い最初の根の LP の行 (サブ MIP の分を避ける)。1T・120 秒・並列 4 なので秒は使わない"""
import json, re, sys
R = {r["name"]: r for r in map(json.loads, open(sys.argv[1]))}; L = sys.argv[2]
def read(n):
    sz = wk = None; add = nz = eq = 0; last = None
    for l in open(f"{L}/{n}_ours_t1_s1.log"):
        m = re.search(r"VALLINK e: linked.*inequalities, (\d+) equations of 3\+ groups; rows \+(\d+) -\d+, nonzeros \+(\d+)", l)
        if m and int(m[2]) > add: eq, add, nz = map(int, m.groups())
        m = re.search(r"root LP size: rows (\d+), free columns (\d+), nonzeros (\d+)", l)
        if m: last = tuple(map(int, m.groups()))
        m = re.search(r"root LP work: ([0-9.]+) tick-s \((\d+) iters", l)
        if m and last and (sz is None or last[0] > sz[0]): sz, wk = last, (float(m[1]), int(m[2]))
    return sz, wk, eq, add, nz
rows = []; no = []
for n in R:
    if not n.endswith("-t_0"): continue
    p = n[:-4]; a, b = read(n), read(p + "-t_d")
    if not a[0] or not b[0]: no.append((p, b[2], b[3])); continue
    rows.append((b[1][0] / max(a[1][0], 1e-9), p, b[2], b[3], a[0][0], b[0][0], b[0][2] / a[0][2], a[1][0], b[1][0], a[0] == b[0] and a[1] == b[1]))
print("| 問題 | 当たる等式 | 足した行 | 根の LP の行 (元 → `ed`) | 非零の比 | LP の手間の比 (元の tick 秒) |\n|---|---|---|---|---|---|")
for q, p, eq, ad, m0, m1, nz, w0, w1, same in sorted(rows, reverse=True): print(f"| {p} | {eq} | {ad} | {m0} → {m1} | {nz:.2f} | " + ("元と同じ LP" if same else f"{q:.2f} ({w0:.3g})") + " |")
print("\n根の LP まで行かない:", no); print("比べた数", len(rows), "同じ LP", sum(r[-1] for r in rows), "手間が 1.1 倍を超える", sum(r[0] > 1.1 for r in rows), "0.9 倍未満", sum(r[0] < .9 for r in rows))
