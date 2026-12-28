import re,sys,glob
import numpy as np
W=[3.48,5.55,31.7,84.,16.6,235.,9063.,2.11,2.11]
R=[];
for f in sorted(glob.glob(sys.argv[1]+"/tk_*.log")):
    A=np.zeros(6)
    for l in open(f):
        m=re.search(r"wall ([\d.]+) ticks (\d+).*raw \[(.*?)\] lx \[.*?\] dom \[(.*?)\]",l)
        if m:
            w,t=float(m[1])*1e9,float(m[2]); pr=int(m[3].split(',')[1]); a,ch,sc,_=map(int,m[4].split(','))
            A+=[w,t-15.65*pr,a,ch,sc,1]
    if A[5] and A[0]>1e9: R.append((f.split('tk_')[-1][:-4],A))
M=np.array([r[1] for r in R]); from itertools import product
# 相対誤差の対数で格子を探す: 手間 = 残り + a*更新の長さ + b*更新の回数 + c*走査
best=min(((np.abs(np.log((M[:,1]+a*M[:,2]+b*M[:,3]+c*M[:,4])/M[:,0])).sum(),a,b,c) for a,b,c in product([.1,.2,.3,.5,.8,1.2,2,4,8,15.65],[0,20,50,100,150,200,300,500],[0,.5,1,2,4,8,15.65])))
print("最良",best)
_,a,b,c=best
for (n,A) in R: print(f"{n:28} 今 {(A[1]+15.65*(A[2]+A[4]))/A[0]:6.2f} 新 {(A[1]+a*A[2]+b*A[3]+c*A[4])/A[0]:5.2f} 残り {A[1]/A[0]:.2f} 更新の平均長 {A[2]/max(A[3],1):.0f} 更新/秒 {A[2]/A[0]:.2f}/ns 走査 {A[4]/A[0]:.2f}/ns")
