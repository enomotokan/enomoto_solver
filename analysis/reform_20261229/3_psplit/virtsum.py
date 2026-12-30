"""仮の実行 (README 10.3) の集計: python3 virtsum.py ログ ..."""
import sys
for f in sys.argv[1:]:
    tot = sav = pw = ww = 0.0; n = nb = np = pc = nw = wc = wi = 0
    for l in open(f):
        t = l.split()
        if l.startswith("N "): n += 1; w = float(t[3]); tot += w; b = t[4] == "1"; nb += b; sav += w * b
        elif l.startswith("P "): np += 1; pw += float(t[3]); pc += t[-1] == "1"
        elif l.startswith("W "): nw += 1; ww += float(t[3]); wc += t[-3] == "1"; wi += "whole inf" in l; pool = t[-1]
        elif l.startswith("TREEPS restart"): tot = sav = pw = ww = 0.0; n = nb = np = pc = nw = wc = wi = 0
    print(f"{f.split('/')[-1]}: 節の LP {n} (閉じた枝の下 {nb}) 手間 {tot:.2e} 省けた {sav:.2e} ({sav / max(tot, 1):.0%}) | W {nw} 回 {ww:.2e} 閉じた {wc} (拡張が実行不能か上限超え {wi}) | P {np} 回 {pw:.2e} 閉じた {pc} | 比 {sav / max(ww + pw, 1):.2f}")
