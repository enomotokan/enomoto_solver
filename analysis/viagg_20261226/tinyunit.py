import sys; sys.argv=["x"]  # tinyrow.md の表。S は使わない
import importlib.util,os
src=open(os.path.join(os.path.dirname(os.path.abspath(__file__)),"tiny.py")).read().split("for T in (int,float):")[0]
exec(src)
for u in (1e-8,1e-9,1e-10,1e-12):
    ex=[("ナップサック 3x+4y+2z<=5",[(int,0,1)]*3,[-5,-6,-3],[([(0,3*u),(1,4*u),(2,2*u)],-I,5*u)]),
        ("割り当て x+y==1 と x<=z",[(int,0,1)]*3,[1,2,3],[([(0,u),(1,u)],u,u),([(0,u),(2,-u)],-I,0)]),
        ("配合 x+2y>=1.5 (連続)",[(float,0,1)]*2,[1,3],[([(0,u),(1,2*u)],1.5*u,I)]),
        ("1 項 2x<=1 (連続)",[(float,0,1)],[-1],[([(0,2*u)],-I,u)])]
    for n,v,c,r in ex:
        r1=[([(j,a/u) for j,a in q],l/u if abs(l)<I else l,w/u if abs(w)<I else w) for q,l,w in r]
        print("R u=%g"%u,n,"| 正しい値",us(v,c,r1)[0],"| 当方",us(v,c,r)[0],"| HiGHS",hs(v,c,r)[0])
