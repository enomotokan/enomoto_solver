"""候補 Z の数えの集計: python3 count_ana.py ログ... (run_dc.py の logs/*.log.gz)。TABROWS・TABADD・TABTIGHT を問題ごとにまとめる。
ラウンド = 根の分離の呼び出し (再スタートの後の根も含む)。切られた = 上限で切る前の行 > 上限。区切り = 点の順の位置で上限を 8 等分。
働く = 切られたラウンドで、予算 (TAB_NNZ_CBC) で先に止まっていないもの (上限が本当に縛っているラウンド)。"""
import gzip, json, re, sys
from pathlib import Path
rows = []; tot = [[0.0] * 8 for _ in range(5)]
for f in sys.argv[1:]:
    p = re.match(r"[^_]+_(.*)_s\d+(_t\d+)?_ours", Path(f).name).group(1)
    n = hit = bind = bud = 0; av = []; seg = {k: [0.0] * 8 for k in ("rows", "nnz", "made", "work")}
    hs = {k: [0.0] * 8 for k in ("rows", "made", "work")}; add = [0] * 9; tight = [0] * 9; clk = 0; lim = 0
    for l in gzip.open(f, "rt", errors="replace"):
        if l.startswith("TABROWS {"):
            d = json.loads(l[8:]); n += 1; h = d["avail"] > d["limit"]; hit += h; b = h and not d["budget"]; bind += b; bud += d["budget"]
            av.append(d["avail"]); lim = max(lim, d["limit"]); clk = d["clock"]
            for k in seg: seg[k] = [a + c for a, c in zip(seg[k], d[k])]
            if h:
                for k in hs: hs[k] = [a + c for a, c in zip(hs[k], d[k])]
        elif l.startswith("TABADD {"): add = [a + c for a, c in zip(add, json.loads(l[7:])["n"])]
        elif l.startswith("TABTIGHT {"): tight = [a + c for a, c in zip(tight, json.loads(l[9:])["n"])]
    rows.append((p, n, hit, bind, bud, lim, sorted(av)[len(av) // 2] if av else 0, max(av, default=0), seg, add, tight, clk))
rows.sort(key=lambda r: (-r[3] / max(r[1], 1), -r[2], r[0]))
print("| 問題 | 分離 | 切られた | 働く | 予算で止まり | 上限 | 行 (中央・最大) | 足した全部 (うち tab) | tab の張り付き | 区切りごとの採れた本数 | 張り付き | 作った候補 | 手間 (G) | 最後の根の時計に占める tab の手間 |")
print("|" + "---|" * 14)
for p, n, hit, bind, bud, lim, med, mx, seg, add, ti, clk in rows:
    w = sum(seg["work"])
    print(f"| {p} | {n} | {hit} | {bind} | {bud} | {lim} | {med}・{mx} | {sum(add)} ({sum(add[1:])}) | {sum(ti[1:])} | {'/'.join(map(str, add[1:]))} | {'/'.join(map(str, ti[1:]))} | {'/'.join(f'{x:.0f}' for x in seg['made'])} | {'/'.join(f'{x/1e9:.2f}' for x in seg['work'])} | {w/clk if clk else 0:.3f} |")
print(f"\n問題 {len(rows)}、分離のある問題 {sum(r[1]>0 for r in rows)}、切られたラウンドのある問題 {sum(r[2]>0 for r in rows)}、働く問題 {sum(r[3]>0 for r in rows)}、"
      f"ラウンド計 {sum(r[1] for r in rows)}、切られた {sum(r[2] for r in rows)}、働く {sum(r[3] for r in rows)}")
