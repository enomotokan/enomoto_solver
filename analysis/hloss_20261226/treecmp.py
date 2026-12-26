"""木の進みの比べ: python treecmp.py。HiGHS は表示の Expl. (閉じた葉の重み)・開いた数・木からの再スタートでの 0-1 列の数、
当方は TRSTAT due の q (同じ重み)・open・newly。種 1 のログ。"""
import gzip, re
for p in ("swath3", "csched008", "tr12-30", "unitcal_7", "neos-1456979", "neos-911970", "nexp-150-20-8-5", "neos-3627168-kasai", "neos5", "seymour1"):
    H = gzip.open(f"logs/a_{p}_s1_highs.log.gz", "rt", errors="replace").read()
    A = gzip.open(f"logs/a_{p}_s1_ours.log.gz", "rt", errors="replace").read()
    print("==", p); last = None; bins = re.findall(r"\((\d+) binary", H)[:1]
    for l in H.splitlines():
        m = re.match(r"^ *([A-Za-z] )? *(\d+) +(\d+) +(\d+) +([\d.]+)% +(\S+) +(\S+) .* ([\d.]+)s$", l)
        if m: last = m
        if l.startswith("Restarting search") and last: print(f"  HiGHS 木から: n {last[2]} 開 {last[3]} 葉 {last[4]} 閉 {last[5]}% 界 {last[6]} 解 {last[7]} t {last[8]}")
        m = re.search(r"Model after restart has \d+ rows, \d+ cols \((\d+) bin", l)
        if m: bins.append(m[1])
    if last: print(f"  HiGHS 最後: n {last[2]} 開 {last[3]} 葉 {last[4]} 閉 {last[5]}% 界 {last[6]}  0-1 列 {' → '.join(bins)}")
    for m in re.finditer(r"TRSTAT: due .*?tree (\S+) restarts (\d+) nodes (\d+) open (\d+) q (\S+) .*? lb (\S+) .*?newly (\S+)", A): print(f"  当方 due: n {m[3]} 開 {m[4]} 閉 {float(m[5]):.1%} 界 {float(m[6]):.6g} newly {m[7]}")
    P = re.findall(r"^MIP: +([\d.]+)s nodes +(\d+) open +(\d+) lb (\S+)", A, re.M)
    if P: print("  当方 最後:", P[-1])
