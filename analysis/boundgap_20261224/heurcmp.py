"""根の解探しごとの時間・成否、木の ALNS の回数、LCGBANK の LCG の秒を 3 腕で比べる。python3 heurcmp.py <ログの場所> <問題:種,...>"""
import gzip, re, sys
from pathlib import Path
for ps in sys.argv[2].split(","):
    p, s = ps.split(":"); print("##", p, "種", s)
    for t in ("tn_d", "tn_n", "tn_h"):
        f = next((q for q in (Path(sys.argv[1]) / f"{t}_{p}_ours_s{s}.log.gz", Path(sys.argv[1]) / f"{t}_{p}_ours.log.gz") if q.exists()), None)
        if f is None: continue
        H, lcg, al, ali = [], None, 0, 0
        for l in gzip.open(f, "rt", errors="replace"):
            if (m := re.match(r"MIP: root heuristic (.*?): (found|none) \(([\d.]+)s\)", l)) and float(m[3]) >= 1: H.append(f"{m[1]} {'○' if m[2]=='found' else '×'}{float(m[3]):.0f}")
            elif m := re.search(r"root heuristic (.*?): skipped", l): H.append(m[1] + " 飛")
            elif m := re.search(r"; LCG ([\d.]+)s of ([\d.]+)s", l): lcg = (m[1], m[2])
            elif "new incumbent" in l and "ALNS" in l: ali += 1
            elif re.match(r"MIP:\s+SUBFIX RENS|MIP:\s+.*RENS.*(fix|status)", l): H.append("〔" + re.sub(r"\s+", " ", l.strip())[5:190] + "〕")
        print(" ", t, "LCG", lcg, "ALNS の改善", ali, "|", "、".join(H))
