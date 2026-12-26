# 使い方: ls ログ... | python3 w_cost.py > w_cost.jsonl (リポジトリの根からの道筋を標準入力で渡す)。1 行 = [ログ, 縮み, 費用の見込み, カットのループの秒, 1 回目の再スタートで測った費用]
import gzip,re,sys,json
for f in sys.stdin.read().split():
    f='/home/user/enomoto_solver/'+f
    try: t=gzip.open(f,'rt',errors='ignore').read()
    except Exception: continue
    seg=re.split(r'^MIP: restart (\d+) \((\d+) of',t,flags=re.M)
    if len(seg)<4: continue
    a=re.findall(r'next stage ([\d.]+)s x shrink ([\d.]+) vs restart cost ([\d.]+)s \(estimated\) \(cut loop ([\d.]+)s\): sigmoid \S+ -> restart true',seg[0])
    b=re.search(r'vs restart cost ([\d.]+)s \(measured\)',seg[3])
    if a and b:
        w,s,c,cl=map(float,a[-1]); print(json.dumps([f.split('/')[-1],s,c,cl,float(b[1])]))
