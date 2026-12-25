"""解の更新の出どころ: 既定 (tn_d) と直した形 (tn_n) の、根のカットの終わり・根の解探しの枠・解の更新 (秒、g、出どころ) を並べる。
python3 inctrace.py <ログの場所> <問題:種,...>"""
import gzip, json, re, sys
from pathlib import Path
from rate import solu
I = re.compile(r"^MIP:\s+new incumbent (\S+) at node (\d+) \(([\d.]+)s\) \[(.*?)\]")
for ps in sys.argv[2].split(","):
    p, s = ps.split(":"); v = float(solu[p]["value"])
    for t in ("tn_d", "tn_n"):
        f = next(q for q in (Path(sys.argv[1]) / f"{t}_{p}_ours_s{s}.log.gz", Path(sys.argv[1]) / f"{t}_{p}_ours.log.gz") if q.exists())
        ev, cut, cap, after, skip, res = [], None, None, None, [], None
        for l in gzip.open(f, "rt", errors="replace"):
            if m := I.match(l): ev.append((float(m[3]), abs(float(m[1]) - v) / max(1, abs(v)), m[4], int(m[2])))
            elif l.startswith("CUTSTOP") and cut is None and '"bg":false' in l and '"restarts":0' in l:
                c = json.loads(l[8:]); cut = (c["t"], c["t_loop"], c["rounds"], c["reason"])
            elif (m := re.match(r"MIP: ROOTCAP h: root heuristics budget ([\d.]+)s", l)) and cap is None: cap = float(m[1])
            elif (m := re.match(r"MIP: after root heuristics: incumbent .*\(([\d.]+)s\)", l)) and after is None: after = float(m[1])
            elif "skipped (ROOTCAP budget)" in l: skip.append(re.sub(r"MIP: root heuristic (.*?): skipped.*", r"\1", l.strip()))
            elif l.startswith('{"status"'): res = json.loads(l)
        out = [f"{a:.0f}秒 {b:.3g} [{c}{'' if n == 0 else ' 木'}]" for a, b, c, n in ev]
        if len(out) > 9: out = out[:3] + ["…"] + out[-5:]
        print(f"{p} 種{s} {t}: カット終わり {cut and round(cut[0])} 秒 (ループ {cut and round(cut[1])} 秒・{cut and cut[2]} 回) / 根の解探しの枠 {cap} 秒、終わり {after and round(after)} 秒、飛ばし {skip} / ノード {res and res.get('nodes')}\n    " + " → ".join(out))
