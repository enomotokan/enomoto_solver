"""既定 (SPPHULL なし) の誤答の再現: python3 check_lift.py 11518 liftspp_11518.txt。fuzz_switch.py --wide の種の問題に、和集合で求めた正しい境界を元から書いて既定で解く。
正しい値 -16.4722 (最適解は境界の中にある) に、既定は 5.6830 を optimal と返す。ENOMOTO_MIP_LIFTSPP=0 なら正しい"""
import sys,os,re,subprocess,highspy
sys.path.insert(0,'.'); a=sys.argv[1:]; sys.argv=['x','1','--wide']
import fuzz_switch as f
from enomoto_solver import Model
sd=int(a[0]); q=f.gen(sd); B={}
for l in open(a[1]):
    m=re.match(r'SPPHULL col (\d+) .* -> \[(\S+), (\S+)\]',l)
    if m: B[int(m[1])]=(float(m[2]),float(m[3]))
n=[0]; a0=Model.add_variable
def av(self,ty,lo,up):
    i=n[0]; n[0]+=1
    if i in B: lo,up=B[i]
    return a0(self,ty,lo,up)
print('元',f.ours(q)); Model.add_variable=av; print('締めた境界を元から',f.ours(q))
