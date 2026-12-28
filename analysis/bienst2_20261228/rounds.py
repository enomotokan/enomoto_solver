"""ログから根のカットの周ごとの下界を並べる: python3 rounds.py ログ... (ログごとに「下界の列」と、止めた理由の行)"""
import re, sys
for f in sys.argv[1:]:
    L = open(f, errors="replace").read().splitlines(); o = []; why = []; probe = []
    for l in L:
        m = re.match(r"MIP: cut round (\d+): (\d+) cuts \(of (\d+).*obj (\S+) \((\S+)s\)", l)
        if m: o.append(f"{float(m[4]):.1f}")
        if l.startswith("MIP: cut selection probe (") or l.startswith("MIP: cut loop done") or "-> stop" in l or re.match(r"MIP: cut round \d+: .*; stop", l) or l.startswith("MIP: restart ") or l.startswith("MIP: early restart"): why.append(l[:230])
    print(f"== {f.split('/')[-1]} 周 {len(o)}: " + " ".join(o)); print("   " + "\n   ".join(why[:12]))
