# 札を全部切った版と前の版の答えをビットで比べるための一覧: same.py 開始 件数
import sys; sys.path.insert(0,"/home/user/enomoto_solver/scripts"); import lp_fuzz_wide as w
a,n=map(int,sys.argv[1:3])
for k in range(a,a+n):
    for mip in (False,True):
        s,o,x=w.ours(w.gen(k,mip)); print("@",k,mip,s,repr(o),hash(tuple(x or ())))
