"""机上: 双対証明の走査の「手間」と「刈りで省けた 1 ノードの手間」を、proofpool.md の影の溜めの表 (60 秒・1T・種 1、上限は今のまま) から比べる。
省けた秒 = 刈った割合 × (木の秒 − 証明の秒) ÷ 評価の回数。締めの分は入らない"""
import re
for l in open('/home/user/enomoto_solver/analysis/dynparam_20261223/proofpool.md'):
    c=[x.strip() for x in l.split('|')]
    if len(c)>12 and c[1].endswith('_s1') and '/' in c[11]:
        ev=int(c[3]); pr=float(c[7].split('・')[2].rstrip('%'))/100; a,b=map(float,c[11].split('/'))
        s=a/ev*1e6; g=pr*(b-a)/ev*1e6
        print(f'| {c[1][:-3]} | {s:.0f} | {pr*100:.1f}% | {g:.0f} | {g/s:.2f} |')
