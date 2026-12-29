# 最終の木 (libJ) の秒: 一式 (relJ.sh) の道筋の後に、直列で P58 4T (0.3.8 と交互) → P58 1T (道筋が変わる問題だけ、0.3.8 と交互)
export S=/tmp/claude-0/s/690987479085/scratchpad; export B=$S/bf; export PATH=$S/venv/bin:$PATH OPENBLAS_NUM_THREADS=1; L=$B/relK.txt; : > $L
until grep -q "^path" $B/relJ.txt; do sleep 5; done; sleep 5
sed 's/libF/libJ/g' $B/p58t39f.py > $B/p58t4j.py; rm -f $B/p58t4j_x1.jsonl; echo "始め $(date -u +%H:%M) 負荷 $(cut -d' ' -f1 /proc/loadavg)" >> $L; python3 $B/p58t4j.py $B/p58t4j_x1.jsonl > $B/p58t4j.out 2>&1; echo "t4 $(date -u +%H:%M)" >> $L
# 1T: 札の切/入 (path58f_x1.txt) か、直し 14〜17 の前後 (pathJ.txt) で道筋が変わった問題
python3 - <<'P'
import os
B=os.environ['B']+'/'; P=set(open(B+'p58.txt').read().split()); C=set()
for f in ('path58f_x1.txt','pathJ.txt'):
    for l in open(B+f):
        q=l.split(' | ')
        if len(q)>4 and q[1]=='違う': C.add(q[0])
open(B+'p58c1.txt','w').write('\n'.join(sorted(C&P))+'\n'); print(len(C),len(C&P))
P
sed 's#bf/p58.txt#bf/p58c1.txt#; s/ENOMOTO_MIP_THREADS="4"/ENOMOTO_MIP_THREADS="1"/; s/"--threads","4"/"--threads","1"/' $B/p58t4j.py > $B/p58t1j.py; rm -f $B/p58t1j_x1.jsonl; python3 $B/p58t1j.py $B/p58t1j_x1.jsonl > $B/p58t1j.out 2>&1; echo "t1 $(date -u +%H:%M)" >> $L; echo end >> $L
