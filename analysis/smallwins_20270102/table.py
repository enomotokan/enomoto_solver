"""src の「既定は切」の環境変数の全表 all_off.tsv と、比の記録がある名の表 with_ratio.md を作る (機械の抜き出し。判断は README の表)。
入力: env_all.json (envlist.py)、/tmp/k.json (分類)、/tmp/mentions.json (mine.py)、/tmp/cand.json (cand.py)。"""
import json,re,collections
E=json.load(open('env_all.json'));k=json.load(open('/tmp/k.json'));M=json.load(open('/tmp/mentions.json'));C=json.load(open('/tmp/cand.json'))
off=sorted(set(k['切(文字)']+k['切(説明あり)']))
R=re.compile(r'(?<![\d.])(0\.[89]\d\d|1\.[01]\d\d)(?!\d)')
cl=collections.Counter();rows=[];md=[]
for a in off:
    es=E[a];doc=max((e['doc'] or '' for e in es),key=len).replace('\n',' ').replace('\t',' ')
    n=sum(len(v) for v in M.get(a,{}).values());b=a.replace('ENOMOTO_MIP_','').replace('ENOMOTO_','')
    L=C.get(a,[]);r=[x for x in L if x[0]=='R' and R.search(x[3])];r.sort(key=lambda x:(b not in x[3],-len(re.findall('P58|58 問|解けた|240',x[3]))))
    kind='比の記録あり' if r else '判定の言葉だけ' if L else '記録に名だけ' if n else '記録なし'
    cl[kind]+=1;best=(r or L or [None])[0]
    at=f"{best[1]}:{best[2]}" if best else '';txt=best[3].replace('\t',' ')[:300] if best else ''
    rows.append('\t'.join([a,kind,es[0]['at'],str(n),doc[:200],at,txt]))
    if r: md.append(f"| `{b}` | {at} | {txt[:260].replace('|','/')} |")
open('all_off.tsv','w').write('名前\t記録の種類\tsrcの場所\t記録の行数\t説明\t判定の出どころ\t抜き出し\n'+'\n'.join(rows)+'\n')
open('with_ratio.md','w').write('# 既定が切で、比の記録が見つかった環境変数 (機械の抜き出し、`table.py`)\n\n1 名につき 1 行だけ抜いた。その行の比が別の腕の数字のこともある。判断に使った数字は README の表を見る。\n\n| 名前 | 出どころ | 抜き出し |\n|---|---|---|\n'+'\n'.join(md)+'\n')
print(len(off),dict(cl))
