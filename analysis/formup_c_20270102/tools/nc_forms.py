"""網の切り口の当たりの問題で、HiGHS の前処理の後の形 (_hp) と、切り口の行を足した形 (_nc) を書く: python3 nc_forms.py MPS の置き場 問題 ..."""
import sys, gzip, shutil
from netcut import *
M = sys.argv[1]
for p in sys.argv[2:]:
    m = hpre(read(f'{M}/{p}.mps.gz'), 0, time_limit=20.); write(m, f'{M}/{p}_hp.mps')
    w = run(m, 5, False, 40, 60, log=lambda *a: None)
    if w: write(w, f'{M}/{p}_nc.mps'); print(p, w['info'], flush=True)
    else: print(p, 'なし', flush=True)
