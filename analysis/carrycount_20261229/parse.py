"""再スタートの起き方の表 (carrycount): 当方の全文ログ (ENOMOTO_MIP_LOG=1、.gz も可) から、主の求解の再スタートの時刻・場所 (根か木か)・固定の数を拾う。
python3 parse.py ログ... > 1 行 1 走の JSON"""
import gzip, json, re, sys
from pathlib import Path
RS = re.compile(r"^MIP: restart (\d+) \((\d+) of (\d+) integer columns newly fixed at the root, (\d+) cuts kept\) \(([\d.]+)s\)")
TR = re.compile(r"^MIP: TREE restart: .* at node (\d+)")
def parse(f):
    op = gzip.open if f.endswith(".gz") else open
    r = {"log": Path(f).name, "rst": [], "end": None}; tree = None; tmax = 0.0
    with op(f, "rt", errors="replace") as h:
        try:
            for l in h:
                if l.startswith("MIP: TREE restart"):
                    m = TR.match(l); tree = int(m[1]) if m else -1
                elif l.startswith("MIP: restart "):
                    m = RS.match(l)
                    if m: r["rst"].append([int(m[1]), int(m[2]), int(m[3]), float(m[5]), tree]); tree = None
                elif l.startswith("LCGTHREAD: {"):
                    try: d = json.loads(l[11:]); r.setdefault("lcgt", []).append({k: d.get(k) for k in ("lcg_secs", "conflicts", "restarts", "learned", "tree_clauses", "closed_at")})
                    except ValueError: r.setdefault("lcgt", []).append(None)
                elif l.startswith("MIP: DWBOUND start"): r.setdefault("dw", []).append(l[13:].strip()[:160])
        except EOFError: r["cut"] = True
    return r
if __name__ == "__main__":
    for f in sys.argv[1:]: print(json.dumps(parse(f), ensure_ascii=False))
