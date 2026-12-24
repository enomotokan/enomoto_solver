"""係数の範囲が広い fuzz (lp_fuzz_wide.py mip を 3000 問ずつ、失敗を全部印字する形) の切・入の比べ。種の範囲ごとの出力 v6_<入 1|切 0>_<スレッド>_<開始の種>.txt を読む (置き場は手元)。中身を開始の種の順につないだものが wide_1t_{0,1}.txt"""
import glob,sys
A,B=int(sys.argv[1]),int(sys.argv[2]); T=sys.argv[3]
def cl(l):
  s=l.split()[3]; return "誤答" if s in("optimal","infeasible") else s
done={v:{int(f.split('_')[-1][:-4]) for f in glob.glob(f'/home/user/wk/wide6/v6_{v}_{T}_*.txt') if open(f).read().rstrip().split(chr(10))[-1].startswith('bad')} for v in '10'}; ok=done['0']&done['1']; print('組',len(ok)*3000,'問')
D={}
for v in "10":
  D[v]={}
  for f in glob.glob(f"/home/user/wk/wide6/v6_{v}_{T}_*.txt"):
    b=int(f.split("_")[-1][:-4])
    L=open(f).read().splitlines()
    if A<=b<B and b in ok:
      if not L or not L[-1].startswith("bad"): print("未完",f); continue
      for l in L:
        if l.startswith("seed"): D[v][int(l.split()[1])]=cl(l)
from collections import Counter
print("切",Counter(D["0"].values()),"入",Counter(D["1"].values()))
W={v:{s for s,c in D[v].items() if c=="誤答"} for v in "10"}
print("誤答: 入だけ",sorted(W["1"]-W["0"]),"切だけ",sorted(W["0"]-W["1"]),"両方",len(W["0"]&W["1"]))
print("他: ",[(s,D["0"].get(s),D["1"].get(s)) for s in sorted(D["0"].keys()|D["1"].keys()) if not(D["0"].get(s)==D["1"].get(s))])
