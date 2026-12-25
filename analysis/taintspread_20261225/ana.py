"""TAINTDIAG のログから、捨てられた「閉じた」の広がりを問題ごとの表にする。
使い方: python3 analysis/taintspread_20261225/ana.py  (リポジトリの根から)
節約できた秒の上限 = 求解の終わりの秒 − 最初に捨てた秒 (total)。
食い違い = 捨てた主張「打ち切り値より良い解はない」より良い解が、その走の解・.solu にある。"""
import collections, gzip, json, re
A = "analysis/taintspread_20261225/"
solu = {}
for l in open("scripts/miplib2017-v31.solu"):
    t = l.split()
    if len(t) >= 2: solu[t[1]] = (t[0], float(t[2]) if len(t) > 2 else None)
# .solu の 204.08170701 は整数のずれ 3.7e-6 を含む値。整数を丸めて LP を解き直した値を使う (chk_istanbul.py)
solu["istanbul-no-cutoff"] = ("=opt=", 204.08174924146226)
D = re.compile(r"TAINTDIAG drop (\d+) at \S+s \(LCG thread, total ([\d.]+)s, sense (\S+), limit (\S+), with constant (\S+), from (\d+), engine closed (\w+), conflicts (\d+)")
E = re.compile(r"TAINTDIAG end at \S+ \(LCG thread, total ([\d.]+)s, (\d+) drops, (\S+)s since the first drop, (\S+)s in dropped calls, closed later (\w+)")
rows = [json.loads(l) for l in open(A + "res_td.jsonl")]
st = collections.Counter(); hit = 0; bad = 0
SH = re.compile(r"SHRINK presolve end: restart (\d+), .*free columns \d+ of (\d+)")
UB = re.compile(r"nodes +\d+ open +\d+ lb \S+ ub (\S+)")
print("| 問題 | 状態 | 秒 | 解 | 最適値 (.solu) | 最初に捨てた秒 | 打ち切り値 | from | 捨てた回 | 節約の上限 (秒) | 食い違い |\n|---|---|---|---|---|---|---|---|---|---|---|")
for r in rows:
    q, R = r["problem"], r["result"]; st[R["status"]] += 1
    t = gzip.open(f"analysis/dynparam_20261223/logs/td_{q}_s1_t4_ours.log.gz", "rt", errors="replace").read()
    d, e = D.findall(t), E.findall(t)
    n = sum(int(x[1]) for x in e)
    if not d and not n: continue
    hit += 1
    ref = [v for v in (R["objective"], solu.get(q, (0, None))[1]) if v is not None]
    b = 0; sub = 0; k = None
    sh = [(m.start(), int(m[1]), int(m[2])) for m in SH.finditer(t)]
    for m in D.finditer(t):
        x = m.groups(); s, c = float(x[2]), float(x[4]); ref1 = ref
        # 成分・サブ MIP の求解か: 後に、もっと列の多い問題の「再スタート 0」の求解が始まる
        cur = [h for h in sh if h[0] < m.start()][-1:]
        if cur and any(h[0] > m.start() and h[1] == 0 and h[2] > cur[0][2] for h in sh):
            sub += 1; u = UB.search(t, m.start())   # その求解自身の解と比べる
            v = [float(u[1])] if u and u[1] != "inf" else []
        else:
            v = ref; k = k or x
        ref1 = v
        b += any(s * v < s * c - 1e-9 * max(1, abs(c)) for v in ref1)
    bad += b > 0
    print(f"| {q} | {R['status']} | {R['time']:.1f} | {R['objective']} | {solu.get(q, ('', None))[1]} | {k and k[1]} | {k and k[4]} | {','.join(sorted({x[5] for x in d}))} | {n}{' (成分だけ)' if sub and not k else ''} | {R['time']-float(k[1]) if k else 0:.1f} | {'あり ' + str(b) if b else 'なし'} |")
print(f"\n{len(rows)} 問 {dict(st)}、捨てた回のある問題 {hit}、食い違い {bad}")
