"""logs/*_ncd2.log.gz (切られた LP を 1 行ずつ出した走) から、解き直しが同じ計算の繰り返しかを数える (python3 nodecap_lp.py)"""
import gzip, json, re
print("| 問題 | 切られた | 全スラックから始めて切られた | その解き直しの反復 / 1 回目 | 解き直しで解けた | 続けて切られた手間% | うち同じ計算の繰り返し% | 解き直し全部% | 上限の手間 / 根の LP の手間 |\n|---|---|---|---|---|---|---|---|---|")
for p in ("sing326", "radiationm18-12-05", "trento1", "roi5alpha10n8"):
    prev = None; n = sol = 0; ws = ex = 0.0; r = []; q = []; L = list(gzip.open(f"logs/{p}_q0_ncd2.log.gz", "rt"))
    T = json.loads([l for l in L if l.startswith("NODECAP ")][-1][8:]); tot = T["total"][0]
    for l in L:
        m = re.match(r"NODECAPLP t (\S+) node (\d+) .*?plunge (\d+) .*?cut (\d)(\d) it (\d+) / (\d+) tk (\S+) / (\S+) .*lim_tk (\S+) root_tk (\S+) st (\S+)", l)
        if not m or m[4] != "1": continue
        nd, i1, i2, t1, t2 = int(m[2]), int(m[6]), int(m[7]), float(m[8]), float(m[9])
        n += 1; ex += t2 - t1; sol += m[12] in ("Optimal", "Infeasible", "ObjectiveBound"); q.append(float(m[10]) / float(m[11]))
        if prev == nd - 1 and int(m[3]) > 0: ws += t2 - t1; r.append((i2 - i1) / i1)  # 親が 2 回切られた = 全スラック基底を受け継いだ
        prev = nd if m[5] == "1" else None
    print(f"| {p} | {n} | {len(r)} | {min(r):.2f}〜{max(r):.2f} | {sol} | {100*T['w_run'][0]/tot:.1f} | {100*ws/tot:.1f} | {100*ex/tot:.1f} | {min(q):.2f}〜{max(q):.2f} |")
