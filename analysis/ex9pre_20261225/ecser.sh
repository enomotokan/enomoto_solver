# 前処理だけを 1T で直列に: 0 → c → c2 → 0b (c = ENUMCONF)。ex9・ex10 は s (PRBSHRINK)・cs も。出力 path_ser.jsonl
S=/tmp/claude-0/s/096189777443/scratchpad; cd /home/user/enomoto_solver; T=analysis/ex9pre_20261225/path.py; O=$S/path_ser.jsonl
ARMS="0 c s cs cs2 s2 c2 0b" python3 $T $S/pkfin $O 1 1 200 ex9 ex10
ARMS="0 c c2 0b" python3 $T $S/pkfin $O 1 1 200 neos-578379 reblock166 irish-electricity supportcase10 supportcase37 momentum1 neos-4165869-wannon neos-4722843-widden neos-4306827-ravan neos-4260495-otere neos-4724674-aorere neos-4805882-barwon neos-5114902-kasavu neos-4972437-bojana mzzv11 mzzv42z
python3 - <<'P'
import json
from collections import defaultdict
R=defaultdict(dict)
for r in map(json.loads,open('/tmp/claude-0/s/096189777443/scratchpad/path_ser.jsonl')): R[r['problem']][r['arm']]=r
en=lambda r:round(sum(float(x[3]) for x in r['P']),1)
for p,d in R.items(): print(p,' | '.join(f"{a}: 前処理 {r['total']} 列挙 {en(r)} {r['hash'][:4]}" for a,r in d.items()))
P
