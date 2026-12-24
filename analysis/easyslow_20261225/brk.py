"""当方のログ (ENOMOTO_MIP_LOG=1) から秒の内訳を出す: python3 brk.py ログ.gz ...
前処理 = 最初の木の入り口での「外の時計 − 求解の時計」。根の LP・カット・発見法 (裏のカットの待ちは別の列) は最初の根のもの。
木の入り口 = 最後に木に入った時刻 (外の時計。根で再スタートしていれば、その前の根も含む)、木 = 計 − 最後の木の入り口。木に入らない走は「-」。"""
import gzip, re, sys
print("| 走 | 計 | 前処理 | 根の LP まで | カット | 発見法ほか | 裏のカットの待ち | 木の入り口 | 木 | 根の再スタート |\n|---|---|---|---|---|---|---|---|---|---|")
g = lambda x: "-" if x is None else f"{x:.1f}"
for f in sys.argv[1:]:
    tot = pre = lp = cut = t0 = tl = None; bg = 0.0; nr = 0
    for l in gzip.open(f, "rt", errors="replace"):
        if m := re.match(r"MIP: solve_mip ends ([\d.]+)s", l): tot = max(tot or 0, float(m[1]))
        elif (m := re.match(r"MIP: root LP \S+ \(\d+ iters, ([\d.]+)s\)", l)) and lp is None: lp = float(m[1])
        elif (m := re.match(r"MIP: cut round \d+: \d+ cuts .*obj \S+ \(([\d.]+)s\)", l)) and t0 is None and nr == 0: cut = float(m[1])
        elif (m := re.search(r"background cuts: .*\(waited ([\d.]+)s, ", l)) and t0 is None: bg = float(m[1])
        elif m := re.match(r"MIP: SHRINK presolve end: restart (\d+)", l): nr = max(nr, int(m[1]))
        elif m := re.match(r"TRSTAT: tree start outer ([\d.]+) solve ([\d.]+) restarts (\d+)", l):
            tl = float(m[1])
            if t0 is None: t0 = float(m[2]); pre = tl - t0; clean = nr == 0
    heur = t0 - (cut or lp or 0) - bg if t0 is not None and clean else None
    print("|", " | ".join([f.split("/")[-1].removeprefix("on_").removesuffix(".log.gz"), g(tot), g(pre if t0 is not None and clean else None), g(lp), g(cut - (lp or 0) if cut else None), g(heur), g(bg), g(tl), g(tot - tl if tl and tot else None), str(nr)]), "|")
