cd /home/user/c7; export PYTHONPATH=/home/user/c7/python; W=analysis/comp07_20261225; mkdir -p $W/four
for s in 1 2; do for n in fhnw-binpack4-4 bnatt500 triptim1 neos-859080; do for a in 0 1; do
L=$W/four/${n}_s${s}_a$a.log; r=$(ENOMOTO_MIP_TAINTANA=$a ENOMOTO_MIP_TAINTREOPEN=$a python3 $W/onerun.py $n 4 $s 300 2>$L)
echo "a$a $r | $(grep 'LCGTHREAD: {' $L | sed -E 's/.*"conflicts": ([0-9]+).*"rounds": ([0-9]+).*"closed_at": ([^,]+).*"dropped": ([0-9]+), "drop_at": ([^}]+).*/conf \1 rounds \2 closed \3 dropped \4 at \5;/' | tr '\n' ' ')"
done; done; done
