"""塊を集めて、LP 解が凸包の外にあるかを測る: python3 scan.py 置き場 出力.jsonl 秒(1 問・1 段) 問題...
段: r1 = 1 行だけ (ほかの行は使わない)、r1a = 1 行 + 列に掛かるほかの行の緩め、r2a・r3a・r4a = 分数の列を共有する行を足した塊 (緩めも入れる)。
前の段で外に出た行は、次の段の種にもそのまま使う。乱数は固定。1 塊 = 1 行の JSON。"""
import sys, json, time, random, multiprocessing as mp
from blk import *
def grow(s, i, k, rnd):
    """行 i に、分数の列をいちばん多く共有する (同数なら余裕の小さい) 行を足して k 行にする"""
    B = [i]; S = set(s.R[i][0][s.fr[s.R[i][0]]].tolist())
    while len(B) < k:
        c = {}
        for j in S:
            for r in s.C[j]:
                if r not in B and s.kind[r] not in ("one", "vub"): c[r] = c.get(r, 0) + 1
        if not c: break
        def key(r): a = float(s.R[r][1] @ s.x[s.R[r][0]]); n = max(1.0, np.abs(s.R[r][1]).max()); return (-c[r], min(abs(s.ru[r] - a), abs(a - s.rl[r])) / n > 1e-6, rnd.random())
        q = min(c, key=key); B.append(q); S |= set(s.R[q][0][s.fr[s.R[q][0]]].tolist())
    return B
def run(arg):
    root, name, tl = arg; out = []
    try: s = Inst(root, name)
    except Exception as e: return [dict(p=name, err=repr(e)[:200])]
    rnd = random.Random(1); act = [float(v @ s.x[c]) for c, v in s.R]; T = []
    for i, (c, v) in enumerate(s.R):
        f = int(s.fr[c].sum())
        if f >= 1 and s.kind[i] not in ("one",): T.append(i)
    tight = lambda i: min(abs(s.ru[i] - act[i]), abs(act[i] - s.rl[i])) <= 1e-6 * max(1, np.abs(s.R[i][1]).max())
    main = [i for i in T if s.kind[i] not in ("vub", "clq")]; clq = [i for i in T if s.kind[i] == "clq"]; out.append(dict(p=name, n=s.a["n"], m=s.a["m"], frac=int((s.isint & (abs(s.x - np.round(s.x)) > 1e-6)).sum()), kinds={k: sum(s.kind[i] == k for i in T) for k in ("clq", "kn", "eq", "int", "mix", "vub")}))
    for st, k, aux in (("r1", 1, False), ("r1a", 1, True), ("r2a", 2, True), ("r3a", 3, True), ("r4a", 4, True)):
        t0 = time.time(); A = main + (clq if k > 1 else []); rnd.shuffle(A); A.sort(key=lambda i: not tight(i)); seen = set()
        for i in A:
            if time.time() - t0 > tl: break
            R = grow(s, i, k, rnd); key = tuple(sorted(R))
            if len(R) < k or key in seen: continue
            seen.add(key); t1 = time.time()
            try:
                B = Block(s, R, aux)
                if B.k == 0 or B.k > 150: out.append(dict(p=name, st=st, rows=R, k=B.k, r="skip")); continue
                r = B.dist(tl=5.0); out.append(dict(p=name, st=st, rows=[int(q) for q in R], kd=[s.kind[q] for q in R], k=B.k, aux=B.aux, cap=B.cap, r=r[0], d=round(float(r[1]), 7), it=r[4], t=round(time.time() - t1, 3)))
            except Exception as e: out.append(dict(p=name, st=st, rows=[int(q) for q in R], r="err", e=repr(e)[:150]))
    return out
if __name__ == "__main__":
    root, of, tl = sys.argv[1], sys.argv[2], float(sys.argv[3]); done = {json.loads(l)["p"] for l in open(of)} if os.path.exists(of) else set()
    with mp.Pool(int(os.environ.get("PAR", 3)), maxtasksperchild=1) as P, open(of, "a") as f:
        for r in P.imap_unordered(run, [(root, p, tl) for p in sys.argv[4:] if p not in done]):
            for q in r: f.write(json.dumps(q, ensure_ascii=False) + "\n")
            f.flush()
