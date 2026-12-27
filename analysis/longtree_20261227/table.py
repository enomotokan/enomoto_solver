"""関数ごとの表: python3 table.py <採取の場所> <版> <問題,..> [上位の数]
命令数・外れは cachegrind、秒は perf (回の平均)。関数は実体 (インライン展開は中に含む) で数える。
印「並び」: q1 の 1 命令あたりの秒が ×1 の 1.15 倍以上で、差が 0.05 ns 以上、両方で全体の 1% 以上のもの (測る前に決めた線)。"""
import collections, glob, json, math, re, subprocess, sys
O, V, PS = sys.argv[1], sys.argv[2], sys.argv[3].split(","); TOP = int(sys.argv[4]) if len(sys.argv) > 4 else 25
def dem(ns):
    r = subprocess.run(["llvm-cxxfilt"], input="\n".join(ns) + "\n", capture_output=True, text=True).stdout.splitlines(); return dict(zip(ns, r))
def norm(s):
    s = re.sub(r"\.llvm\.\d+$|\.cold.*$", "", s.strip()); s = re.sub(r" \(\.llvm.*", "", s); s = re.sub(r"\[[0-9a-f]{8,}\]", "", s)
    s = re.sub(r"::h[0-9a-f]{16}$", "", s).replace("'2", ""); s = re.sub(r"__(memmove|memset|memcpy)_\w+", r"\1", s); return "memmove" if s == "memcpy" else s
def cg(f):
    D = collections.defaultdict(lambda: [0] * 9); fn = None
    for l in open(f):
        if l.startswith("fn="): fn = l[3:].rstrip("\n")
        elif l[:1].isdigit() and fn is not None:
            v = l.split(); d = D[fn]
            for i, x in enumerate(v[1:10]):
                if x != ".": d[i] += int(x)
    out = collections.defaultdict(lambda: [0] * 3); m = dem(list(D))
    for k, d in D.items():
        o = out[norm(m[k])]; o[0] += d[0]; o[1] += d[4] + d[7]; o[2] += d[5] + d[8]
    return out
def pf(p, v):
    fs = sorted(glob.glob(f"{O}/perf.{V}.{p}.{v}.r*.txt")); out = collections.Counter(); T = 0
    for f in fs:
        sec = json.load(open(f[:-4] + ".json"))["time"]; R = []
        for l in open(f):
            if l.startswith("#") or not l.strip(): continue
            a = l.rstrip("\n").split("\t"); R.append((int(a[0]), re.sub(r"^\[[.k]\] ", "", a[1].strip()), a[1].startswith("[k]")))
        m = dem([r[1] for r in R]); n = sum(r[0] for r in R)
        for c, s, k in R: out["(カーネル)" if k else norm(m[s])] += c * sec / n / len(fs)
        T += sec / len(fs)
    return out, T, len(fs)
if __name__ == "__main__":
    agg = {}
    for p in PS:
        for v in ("x1", "q1"):
            c = cg(f"{O}/cg.{V}.{p}.{v}.cg"); s, T, n = pf(p, v); a = json.load(open(f"{O}/cg.{V}.{p}.{v}.json")); b = json.load(open(sorted(glob.glob(f"{O}/perf.{V}.{p}.{v}.r*.json"))[0]))
            I = sum(x[0] for x in c.values()); print(f"# {p} {v}: 秒 {T:.1f} ({n} 回) 命令 {I/1e9:.1f}G ns/命令 {T/I*1e9:.3f} L1外れ {sum(x[1] for x in c.values())/I*1e3:.2f}/千 L2外れ {sum(x[2] for x in c.values())/I*1e3:.2f}/千 ノード {a['nodes']}/{b['nodes']} {'同じ' if (a['nodes'],a['obj'],a['bound'])==(b['nodes'],b['obj'],b['bound']) else '**道筋が違う**'}")
            for k in set(c) | set(s):
                d = agg.setdefault(k, {}).setdefault(v, [0.0] * 4)
                # 問題ごとに全体で割って足す (どの問題も同じ重み)
                d[0] += c[k][0] / I / len(PS) if k in c else 0; d[1] += s[k] / T / len(PS); d[2] += c[k][2] / 1e6 if k in c else 0
            agg.setdefault("__" + p, {})[v] = (c, s, I, T)
    print("\n関数 | 命令 % ×1 | 命令 % q1 | 秒 % ×1 | 秒 % q1 | ns/命令 ×1 | q1 | 比 (問題の中央値) | L2 外れ 百万 ×1 | q1 | 印")
    rows = [(max(d.get("x1", [0]*4)[1], d.get("q1", [0]*4)[1]), k) for k, d in agg.items() if not k.startswith("__")]
    for w, k in sorted(rows, reverse=True)[:TOP]:
        x, q = agg[k].get("x1", [0]*4), agg[k].get("q1", [0]*4); R = []; n1 = n2 = i1 = i2 = 0
        for p in PS:
            t = agg["__" + p]
            u = [(t[v][1][k], t[v][0][k][0] if k in t[v][0] else 0, t[v][3]) for v in ("x1", "q1")]
            if all(a > .005 * T and i > 0 for a, i, T in u): R.append(u[1][0] / u[1][1] / (u[0][0] / u[0][1])); n1 += u[0][0]; i1 += u[0][1]; n2 += u[1][0]; i2 += u[1][1]
        R.sort(); a, b = (n1 / i1 * 1e9, n2 / i2 * 1e9) if i1 and i2 else (0, 0); r = R[len(R) // 2] if R else 0
        print(f"`{k[-70:]}` | {x[0]*100:.1f} | {q[0]*100:.1f} | {x[1]*100:.1f} | {q[1]*100:.1f} | {a:.3f} | {b:.3f} | {r:.2f} ({len(R)}) | {x[2]:.1f} | {q[2]:.1f} | {'並び' if r >= 1.15 and b - a >= .05 and min(x[1], q[1]) >= .01 else ''}")
