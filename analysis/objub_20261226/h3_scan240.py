"""240 問で、前処理の終わりの解を目的の行に入れたときの縮みの見積もり (`ENOMOTO_MIP_OBJUB=km3` のログの `estimated reduction`) を集める。

python3 h3_scan240.py ログのフォルダ 最適値の一覧 (json) > res_h3scan240_WIDECOEF.jsonl     (要約は標準エラーへ)
1 周目 (元の前処理の後) の見積もりのうち一番大きいもの f と、その解の値・最適との差。2 周目からは縮んだ後の問題に対する値なので別に数だけ持つ。
"""
import glob, json, os, re, sys
solu = json.load(open(sys.argv[2])); out = []; st = {}
R = re.compile(r'OBJUB: solution (\S+) after the presolve \(([\d.]+)s\); estimated reduction (-?[\d.]+) .*?\((\d+) columns fixed, (\d+) rows redundant\) \(estimate ([\d.]+)s\); (presolving again)?')
L = re.compile(r'OBJUB 3: Local-MIP in the presolved problem from (\S+): (no solution|\S+) \(([\d.]+)s')
for f in sorted(glob.glob(sys.argv[1] + '/*.log')):
    n = os.path.basename(f)[:-4]; t = open(f, errors='replace').read()
    e = [(float(z), float(s), float(r), int(c), int(w), float(te), bool(a)) for z, s, r, c, w, te, a in R.findall(t)]
    k = next((i + 1 for i, x in enumerate(e) if x[6]), len(e)); first = e[:k]
    v = solu.get(n); v = v.get('value') if isinstance(v, dict) else v[-1] if isinstance(v, list) else v
    try: v = float(v)
    except (TypeError, ValueError): v = None
    b = max(first, key=lambda x: x[2], default=None)
    out.append(dict(name=n, f=b and b[2], z=b and b[0], opt=v, gap=b and v is not None and abs(b[0] - v) / max(1.0, abs(v)) or (0.0 if b and v is not None else None), pre_s=b and b[1], cols=b and b[3], rows=b and b[4], est_s=round(sum(x[5] for x in e), 3), laps=sum(x[6] for x in e), lmip=[(a, z, float(s)) for a, z, s in L.findall(t)], root='root LP size' in t or 'SHRINK root LP end' in t))
for r in out: print(json.dumps(r, ensure_ascii=False))
