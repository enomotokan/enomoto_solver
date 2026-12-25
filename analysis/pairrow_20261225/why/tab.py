"""why/logs のログから 1 走 1 行の表を作る: tab.py <結果 jsonl> [問題]。根 (最初のカットのループ) の下界・秒・カットの本数、再スタート、ノード、LP あたりの反復、終わりの上下界"""
import gzip,json,re,sys
from pathlib import Path
F=Path(sys.argv[1]); only=sys.argv[2] if len(sys.argv)>2 else None
def f(x): return f'{x:.2f}' if isinstance(x,(int,float)) else '-'
rows=[json.loads(l) for l in open(F)]
rows.sort(key=lambda r:(r['problem'],r['threads'],r['seed'],r['arm']))
print('| 問題 | T | 種 | 腕 | 状態 | 秒 | 解 | 下界 | 根の下界 (1 回目) | カット 加/LP | ループ秒 | 再始動 | 固定の和 | ノード | 反復/LP | LP秒 |')
print('|'+'---|'*16)
for r in rows:
    if only and r['problem']!=only: continue
    p=F.parent/('logs9' if F.name=='res9.jsonl' else 'logs')/f"{r['problem']}_{r['arm']}_t{r['threads']}_s{r['seed']}.log.gz"
    L=gzip.open(p,'rt').read()
    c=re.search(r'cut loop done: (\d+) cuts added, (\d+) in LP.*?-> ([\d.e+-]+)',L)
    cl=re.search(r'cut loop ([\d.]+)s',L)
    rs=[int(x) for x in re.findall(r'MIP: restart \d+ \((\d+) of',L)]
    nd=re.findall(r'node diag: nodes.*',L)
    it=re.search(r'iters[^(]*\(([\d.]+)/LP\)',nd[-1]) if nd else None
    ls=re.search(r'LP(?: secs)? ([\d.]+)s?',nd[-1]) if nd else None
    print('|',' | '.join([r['problem'],r['threads'],r['seed'],r['arm'],r['status'],f(r.get('time')),f(r.get('objective')),f(r.get('bound')),f(float(c[3])) if c else '-',f'{c[1]}/{c[2]}' if c else '-',cl[1] if cl else '-',str(len(rs)),str(sum(rs)),str(r.get('nodes')),it[1] if it else '-',ls[1] if ls else '-']),'|')
