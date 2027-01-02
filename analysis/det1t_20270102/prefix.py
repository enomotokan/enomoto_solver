"""時間の上限に着いた本を含む問題の書き出しを、共通の長さだけ比べる: python3 prefix.py <loadcheck の --keep の置き場> 問題…
最後に着いた本の終わりの数行は上限で切れた LP なので、割れの行がその本の終わりの近くなら割れではない (行数と見比べる)。"""
import glob,sys,collections
D=sys.argv[1]
for p in sys.argv[2:]:
    T=collections.defaultdict(list)
    for f in glob.glob(f"{D}/{p}.[0-9].*"): T[f[len(f"{D}/{p}.")+2:]].append((f[len(f"{D}/{p}."):][0],open(f).read().splitlines()))
    o=[]
    for t,L in sorted(T.items()):
        # 最後の行は上限で切れた LP かもしれないので外す
        n=max(0,sorted(len(l) for _,l in L)[-2]-1) if len(L)>1 else 0
        i=next((i for i in range(n) if len({l[i] for _,l in L if i<len(l)-1})>1),None)
        o.append(f"{t} 行数 {sorted(len(l) for _,l in L)} "+("一致" if i is None else f"**{i+1} 行目で割れ**\n      "+"\n      ".join(k+": "+l[i] for k,l in L if i<len(l)-1)))
    print(p,*o,sep="\n   ")
