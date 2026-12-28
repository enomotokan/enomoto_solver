"""3 節の内訳: python parts.py → out/parts.txt
4T の求解ごとに、主スレッドが眠っていた秒 (0.5 秒の区間で CPU 0.2 未満の割合)、行の列挙 (PRBENUM)、内点の丸め (interior rounding)、
並列の sub-MIP の終わりを待った秒 (「parallel sub-MIP (…): status」の行の直前の、行が出ない間)、裏のカットを待った秒を出す。1T の同じ部品も並べる。"""
import gzip, json, re
from collections import defaultdict
from phases import R, D, load
def one(k):
    lines, end, lcg, rl, tree = load(k)
    tr = tree if tree is not None else end
    o = defaultdict(float); p = 0.0; cur = 0.0
    for t, s in lines:
        m = re.search(r"PRELCG P pass (\d+): .*enumeration ([0-9.]+)s", s)
        if m:
            e = float(m[2])
            o["enum"] += e - cur if m[1] != "1" and e >= cur else e
            cur = e
        m = re.search(r"interior rounding: \d+ interior points.*\(([0-9.]+)s\)", s)
        if m and t <= tr: o["int"] += float(m[1])
        if re.search(r"parallel sub-MIP (\(|stopped)", s) and "started" not in s: o["sub"] += t - p
        m = re.search(r"(?:determ: waited|ERWAIT: waited) ([0-9.]+)s", s)
        if m: o["bg"] += float(m[1])
        m = re.search(r"root node strong branching: .* ([0-9.]+)s$", s)
        if m and t <= tr + 5: o["sb"] += float(m[1])
        p = t
    with gzip.open(D / f"out/logs/{k[0]}_t{k[1]}_s{k[2]}.cpu.gz", "rt") as f: C = json.load(f)
    # 主スレッド = Python のスレッド (いちばん若い番号) を除き、最後まで残っていて CPU を 0.25 × 実時間以上使った中で、いちばん若い番号
    E = C[-1][1] if len(C[-1][1]) > 3 else C[-2][1]
    tids = sorted((x for x in E if x != "P"), key=int)
    main = next((x for x in tids[1:] if E[x] > 0.2 * end), max(tids[1:], key=lambda x: E[x]))
    sl = []
    for (a, A), (b, B) in zip(C, C[1:]):
        if main in A and main in B and b > a:
            idle = max(0.0, (b - a) - (B[main] - A[main]))
            w = max(0.0, min(b, tr) - a) / (b - a)
            if (B[main] - A[main]) < 0.4 * (b - a):
                nx = next(((t, z) for t, z in lines if t >= b - 0.25), (end, "(終わり)"))
                sl.append((a, b, idle, nx[1]))
                o["idle_root"] += idle * w; o["idle_tree"] += idle * (1 - w)
    o["_sl"] = sl
    o["root"] = tr; o["tree"] = end - tr
    return o
if __name__ == "__main__":
    K = ["root", "tree", "enum", "int", "sub", "bg", "sb", "idle_root", "idle_tree"]
    print("| 問題 | 種 | T | 秒 | 根まで | 木 | 列挙 | 内点の丸め | 並列 sub-MIP 待ち | 裏のカット待ち | 根の強分枝 | 主スレッドの眠り (根) | 同 (木) |\n" + "|---" * 13 + "|")
    for k in sorted(R, key=lambda k: (list(dict.fromkeys(x[0] for x in R)).index(k[0]), k[2], k[1])):
        o = one(k); print(f"| {k[0][:20]} | {k[2]} | {k[1]} | {R[k]['result']['time']:.1f} | " + " | ".join(f"{o[x]:.1f}" for x in K) + " |")
