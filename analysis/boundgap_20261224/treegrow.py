"""小さい木の下界の伸びから、その後の伸びと閉じるまでのノード数を見積もれるか (HEAD5 の依頼 12-24、机上)。
模型: 木の下界 = b0 + a log2(ノード数)。a は始めの N0 ノードから取る。
python3 treegrow.py <ログ...>   (名前は <札>_<問題>[_s<種>]_ours.log.gz)
点は TREETK の行 (2 の冪、16 から) で、木 (再スタートで区切る) ごとに分ける。TREETK の lb は目的の定数を二重に足すので、経過の行の lb に挟まれる
ようにずれを決めて引く。lb は「後の最小」に下げる (一時的に高い値を除く)。"""
import json, math, re, sys
from pathlib import Path
from logparse import _open, _o
A = Path(__file__).resolve().parents[1]
solu = json.loads((A / "rel240c_20261204/solu.json").read_text())
TT = re.compile(r"TREETK nodes (\d+) secs (\S+) total_tk (\S+) lb (\S+) open (\d+)")
CT = re.compile(r"CUTTK round (\d+) obj (\S+) tk \S+ rows \d+ nnz \d+ total_tk (\S+) secs (\S+)")


def trees(p):
    """木ごとの dict(b0 根の下界, ts 始まりの秒, tk [(n, lb, 秒, 手間)], ml [(秒, n, lb)], rnd カット 1 ラウンドの秒, end 'restart'|'close'|'limit')、結果"""
    out = []; cur = None; b0 = None; ct = []; rnd = None; res = None
    for l in _open(p):
        if l.startswith('{"status'): res = json.loads(l); continue
        if m := CT.match(l):
            x = (int(m[1]), float(m[4]))
            while ct and (ct[-1][0] >= x[0] or ct[-1][1] > x[1]): ct.pop()
            ct.append(x); continue
        if l.startswith("CUTSTOP"):
            c = json.loads(l[8:]); b0 = c["obj1"]; ct.append((c["rounds"], c["t"])); y = ct[-6:]
            rnd = (y[-1][1] - y[0][1]) / (len(y) - 1) if len(y) > 1 else None; ct = []; continue
        if m := re.match(r"TRSTAT: tree start outer \S+ solve (\S+) restarts \d+ lb (\S+)", l):
            cur = dict(b0=b0 if b0 is not None else float(m[2]), ts=float(m[1]), tk=[], ml=[], rnd=rnd, end="limit"); out.append(cur); continue
        if re.match(r"MIP: restart (\d+) \(.*\((\d+\.\d+)s\)\s*$", l):
            if cur: cur["end"] = "restart"
            cur = None; b0 = None; ct = []; continue
        if cur is None: continue
        if m := TT.match(l): cur["tk"].append((int(m[1]), float(m[4]), float(m[2]), float(m[3]))); continue
        if (m := _o.match(l)) and "inf" not in m[4]: cur["ml"].append((float(m[1]), int(m[2]), float(m[4])))
    if cur and res and res["status"] == "optimal": cur["end"] = "close"
    return out, res


def clean(t):
    """TREETK のずれを引き、後の最小に下げる。[(n, lb, 秒, 手間)]"""
    ml = t["ml"]
    m = math.inf; mm = []
    for s, n, v in reversed(ml): m = min(m, v); mm.append((s, n, m))
    mm = mm[::-1]; pts = []; m = math.inf
    for x in reversed(t["tk"]):
        if not math.isfinite(x[1]): continue
        m = min(m, x[1]); pts.append((x[0], m, x[2], x[3]))
    pts = pts[::-1]
    # ずれ = 前後の経過の行との差のうち最も多く出る値 (下界は階段状なので、同じ段の行どうしの差が本当のずれになる)
    ds = []; tol = 2e-8 * max(1.0, abs(t["b0"]), *(abs(p[1]) for p in pts)) if pts else 0.0
    for n, v, s, _ in pts:
        b = [y for y in mm if y[1] <= n]; a = [y for y in mm if y[1] >= n]
        ds += [v - y[-1 if y is b else 0][2] for y in (b, a) if y]
    off = 0.0
    if ds:
        c = [(sum(abs(d - e) <= 2 * tol for e in ds), -abs(d), d) for d in ds]; k = max(c)
        off = k[2] if k[0] >= 2 or not mm else min(ds, key=abs)
        if abs(off) <= 1e-4 * max(1.0, abs(t["b0"])): off = 0.0
    return [(n, max(v - off, t["b0"]), s, k) for n, v, s, k in pts], off


def med(x):
    x = sorted(x); return x[len(x) // 2] if len(x) % 2 else (x[len(x) // 2 - 1] + x[len(x) // 2]) / 2


def q(x, f): x = sorted(x); return x[min(len(x) - 1, int(f * len(x)))]


def main(files):
    N0S = (16, 32, 64, 256, 1024); R = []
    for f in files:
        nm = Path(f).name; m = re.match(r"(?:m_|p58nc_def_)(.+?)(?:_s(\d+))?_ours\.log\.gz", nm)
        if not m: continue
        T, res = trees(f)
        if res and res["status"] == "optimal": U = res["objective"]
        elif solu.get(m[1], {}).get("value") is not None: U = solu[m[1]]["value"]
        else: continue
        for i, t in enumerate(T):
            if len(t["tk"]) < 2: continue
            P, off = clean(t); R.append(dict(p=m[1], s=m[2] or "1", i=i, t=t, P=P, off=off, res=res, U=U))
    print("木の数", len(R), "問題", len({r["p"] for r in R}), "閉じた木", sum(r["t"]["end"] == "close" for r in R))
    sgn = lambda r: 1 if r["res"] is None or r["res"].get("bound") is None or abs(r["P"][-1][1] - r["res"]["bound"]) <= abs(-r["P"][-1][1] - r["res"]["bound"]) else -1
    detail = []
    for N0 in N0S:
        ra = []; z0 = zz = nz = 0; est = []; cost = []; inf = 0
        for r in R:
            D = {n: (v, s) for n, v, s, _ in r["P"]}
            if N0 not in D: continue
            nE, vE = r["P"][-1][0], r["P"][-1][1]; b0 = r["t"]["b0"]; U = r["U"] * sgn(r)
            sc = max(1.0, abs(U)); a0 = (D[N0][0] - b0) / math.log2(N0) / sc; r_a = None
            if r["t"]["rnd"]: cost.append((D[N0][1] - r["t"]["ts"]) / max(r["t"]["rnd"], 1e-3))
            if nE >= 4 * N0:
                a1 = (vE - D[N0][0]) / math.log2(nE / N0) / sc
                if a0 <= 1e-9: z0 += 1; zz += a1 <= 1e-9; nz += a1 > 1e-9
                else: r_a = a1 / a0; ra.append(r_a)
            e = None
            if r["t"]["end"] == "close" and r["i"] >= 0:
                act = r["res"]["nodes"]; act = max(act, nE) if r["i"] == 0 else nE * 1.5
                if act >= 2 * N0:
                    if a0 <= 1e-9: inf += 1
                    else: e = math.log10(N0) + max(0.0, U / sc - D[N0][0] / sc) / a0 * math.log10(2) - math.log10(act); est.append((e, r["p"], r["s"], act))
            detail.append((N0, r["p"], r["s"], r["i"], a0, r_a, e))
        n = len(ra) + z0
        if not n: continue
        print(f"\nN0={N0}: 後の伸びを比べられる木 {n}。始めの伸び 0 が {z0} (うち後で伸びた {nz}・後も 0 {zz})")
        if ra:
            print(f"  後の a ÷ 始めの a: 中央 {med(ra):.2f}  四分位 {q(ra,.25):.2f}〜{q(ra,.75):.2f}  10〜90% {q(ra,.1):.2f}〜{q(ra,.9):.2f}  2 倍以内 {sum(.5<=x<=2 for x in ra)}/{len(ra)}")
        if est:
            x = [e[0] for e in est]
            print(f"  閉じた木の見積もり log10(見積もり÷実際): {len(x)} 本 (ほかに始めの伸び 0 で見積もり不能 {inf})  中央 {med(x):.2f}  四分位 {q(x,.25):.2f}〜{q(x,.75):.2f}  最小・最大 {min(x):.1f}・{max(x):.1f}  1 桁以内 {sum(abs(y)<=1 for y in x)}/{len(x)}")
        if cost: print(f"  N0 までの秒 ÷ カット 1 ラウンドの秒: 中央 {med(cost):.1f}  四分位 {q(cost,.25):.1f}〜{q(cost,.75):.1f}")
    # 模型どおりなら、最後の 2 倍 (ノードの半分以上) の前に残る間隙は a 1 つ分 = 全体の 1 / log2(ノード数)
    g = []
    for r in R:
        if r["t"]["end"] != "close" or r["P"][-1][0] < 64: continue
        U = r["U"] * sgn(r); G = U - r["t"]["b0"]
        if G > 1e-9 * max(1, abs(U)): g.append(((U - r["P"][-1][1]) / G, 1 / math.log2(r["P"][-1][0] * 1.5), r["p"]))
    if g:
        x = [y[0] for y in g]
        print(f"\n閉じた木 {len(g)} 本: 最後の 2 の冪のノード数 (全体の 50〜100%) の時点で残る間隙 ÷ 根の間隙: 中央 {med(x):.2f} 四分位 {q(x,.25):.2f}〜{q(x,.75):.2f} (模型なら中央 {med([y[1] for y in g]):.2f})")
    json.dump([dict(p=r["p"], s=r["s"], i=r["i"], end=r["t"]["end"], b0=r["t"]["b0"], off=r["off"], rnd=r["t"]["rnd"], ts=r["t"]["ts"], P=r["P"], nodes=r["res"] and r["res"].get("nodes")) for r in R], open("/tmp/claude-0/s/787853446234/scratchpad/treegrow.json", "w"))
    json.dump(detail, open("/tmp/claude-0/s/787853446234/scratchpad/treegrow_d.json", "w"))


if __name__ == "__main__": main(sys.argv[1:])
