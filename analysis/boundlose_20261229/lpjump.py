"""リポジトリのログから、根のカットの LP 1 回の反復が、その周回でのそれまでの中央の何倍かを数える。
使い方: python3 lpjump.py > lpjump.md  (明細は lpjump.jsonl)
重い LP = それまでの中央 (5 回以上あるとき) の 20 倍以上、かつ 5000 反復以上。根の LP の反復は別の欄に出す。
「past」の行 (進みを理由に上限を越えた LP) は、捨てて解き直したときに cut round の行の反復が解き直しの分だけになるので、そちらを採る。"""
import re, glob, gzip, json, os, statistics as st, collections, sys
from multiprocessing import Pool
R = re.compile(r"cut round (\d+): (\d+) cuts \(of .*?LP (\d+) iters\)(?:.*\(([\d.]+)s\)\s*$)?")
P = re.compile(r"cut round (\d+): cut LP went past the cap (\d+) on progress: (\w+) after (\d+) iters")
# 問題の名は analysis/ と benchmarks/ の結果の json に出る名から引く (lpjump_names.txt)
NAMES = sorted((l.strip() for l in open("lpjump_names.txt") if l.strip()), key=len, reverse=True)
PAT = [(n, re.compile(r"(?<![A-Za-z0-9])" + re.escape(n) + r"(?![A-Za-z0-9]|-\d)")) for n in NAMES]
def prob(f):
    b = os.path.basename(f)
    for n, r in PAT:
        if n in b and r.search(b): return n
    # 名が「_」でつながった中にあるとき
    for n in NAMES:
        if len(n) >= 5 and n in b: return n
    return None
def base(p):
    """並べ替えの印 (__q1・_p1 など) を外す"""
    return re.sub(r"(__q\d+|_[qp]\d+)$", "", p) if p else p
def one(f):
    try:
        t = (gzip.open(f, "rt", errors="replace") if f.endswith(".gz") else open(f, errors="replace"))
        its, out, past, n, seen, t0, tot = [], [], {}, 0, False, None, 0.0
        for l in t:
            if "cut round" not in l: continue
            m = P.search(l)
            if m: past[int(m[1])] = (int(m[2]), m[3], int(m[4])); continue
            m = R.search(l)
            if not m: continue
            seen = True
            k, it = int(m[1]), int(m[3])
            if k == 1: its, t0 = [], None
            t1 = float(m[4]) if m[4] else None
            dt = t1 - t0 if t1 is not None and t0 is not None and t1 >= t0 else None
            if t1 is not None: t0 = t1
            pp = past.pop(k, None); x = max(it, pp[2] if pp else 0)
            if len(its) >= 5:
                n += 1; md = st.median(its)
                if x >= 5000 and x >= 20 * max(md, 1): out.append((k, x, md, pp[1] if pp else "-", pp[0] if pp else None, dt, t1))
            its.append(it)
        return (f, base(prob(f)), n, out) if seen else None
    except Exception as e:
        return (f, "ERR " + type(e).__name__, 0, [])
if __name__ == "__main__":
    fs = [f for p in ("*.log", "*.log.gz") for f in glob.glob("/home/user/enomoto_solver/analysis/**/" + p, recursive=True)]
    with Pool(3) as p: r = [x for x in p.imap_unordered(one, fs, 50) if x]
    err = [x for x in r if x[1] and x[1].startswith("ERR")]; r = [x for x in r if x not in err] if err else r
    with open("lpjump.jsonl", "w") as g:
        for f, p, n, o in sorted(r):
            for q in o: g.write(json.dumps([os.path.relpath(f, "/home/user/enomoto_solver/analysis"), p, *q], ensure_ascii=False) + "\n")
    sec = collections.defaultdict(list)
    a = collections.defaultdict(lambda: [0, 0, 0, 0, 0, 0, 0]); 
    for f, p, n, o in r:
        p = p or "(名前不明) " + os.path.basename(f)[:30]; z = a[p or "(名前不明) " + os.path.basename(f)[:30]]; z[0] += 1; z[1] += n; z[2] += bool(o); z[3] += len(o)
        for k, x, md, s, c, dt, t1 in o:
            sec[p].append((dt or 0, (dt or 0) / t1 if t1 else 0))
            z[4] = max(z[4], x); z[5] = max(z[5], x / max(md, 1)); z[6] += s == "TimeLimit"
    print(f"ログ {len(fs)} 本、うちカットの周の行のあるもの {len(r)} 本 (読めない {len(err)})、問題 {len({x[1] for x in r if x[1]})}、数えた周 {sum(x[2] for x in r)}、重い LP {sum(len(x[3]) for x in r)} 本\n")
    print("| 問題 | ログ | 重い LP の出たログ | 重い LP | 最大の反復 | 最大の倍率 | 時間の安全網で終わり | その周の秒 中央・最大 | 5 秒以上かつ根のその時点までの 3 割以上 |\n|---|---|---|---|---|---|---|---|---|")
    for p, z in sorted(a.items(), key=lambda t: -t[1][2]):
        if z[3]: print(f"| {p} | {z[0]} | {z[2]} | {z[3]} | {z[4]} | {z[5]:.0f} | {z[6]} | {st.median(x for x, _ in sec[p]):.1f}・{max(x for x, _ in sec[p]):.1f} | {sum(x >= 5 and y >= .3 for x, y in sec[p])} |")
