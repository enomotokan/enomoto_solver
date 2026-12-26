S=/tmp/claude-0/s/646460386404/scratchpad; cd /home/user/enomoto_solver; rm -f $S/scr_*.jsonl
L="$( (cat analysis/det1t_20261210/p58.txt; tr ' ' '\n' < analysis/symkeep_20261209/symprobs.txt; printf 'co-100\nicir97_tension\nneos-4738912-atrato\nsatellites2-40\nneos-3627168-kasai\nsct2\nuccase12\n'; ls /home/user/miplib_dl/*.mps | xargs -n1 basename | sed 's/.mps$//') | sort -u)"
echo $L | wc -w; echo "$L" > $S/scrl; split -n r/3 $S/scrl $S/scrl.
for k in aa ab ac; do nice -n 10 python3 $S/scr.py $S/scr_1_$k.jsonl 1 1 "" $(cat $S/scrl.$k) & done; wait
echo SCR1DONE
