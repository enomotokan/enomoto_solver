import sys,numpy as np,collections
import sys; sys.path.insert(0,str(__import__('pathlib').Path(__file__).parent))
sys.path.insert(0,str(__import__('pathlib').Path(__file__).resolve().parents[2]/'presgap_20270102/tools'))
from lib import *; import mscale
p=sys.argv[1]; m=read(__import__('os').environ.get('W','.')+'/'+p+'.mps.gz')
q=hpre(m); q=q[0] if isinstance(q,tuple) else q
print('前処理の後',q['A'].shape, 'LP',lp(q,tl=300)[:2])
# 前処理の後の形に、連続のまま整数の値を取る列の判定も入れる
exec(open(str(__import__('pathlib').Path(__file__).parent/'mscale2.py')).read().split("p=sys.argv[1]")[0].split("from lib import *; import mscale")[1])
I2=implint(q); qq=dict(q); qq['I']=I2; print('整数の値の連続',int(I2.sum()-q['I'].sum()))
F=mscale.find(qq); print('行',len(F),collections.Counter(len(f[1]) for f in F).most_common(5))
if F:
  q2=mscale.add(q,F); print('足した LP',lp(q2,tl=300)[:2]); write(q2,__import__('os').environ.get('W','.')+'/'+p+'_msp.mps'); write(q,__import__('os').environ.get('W','.')+'/'+p+'_hp.mps')
