S=/tmp/claude-0/s/879952414304/scratchpad; export OPENBLAS_NUM_THREADS=1
python3 $S/path58_37.py 60; echo "P58_END $(date -u +%H:%M)"
sed 's/v37a/v37b/g; s#/o37/#/o37b/#g' $S/sym37.sh | sed '/unb/d; /mem1/d' > $S/sym37b.sh; bash $S/sym37b.sh; echo "SYM_END $(date -u +%H:%M)"
cd /; for t in 1 4; do for s in 37 30 130 35 65 103; do for v in v36b v37b; do echo "unb $s ${t}T $v $(PYTHONPATH=$S/$v/python python3 $S/mem1.py $t $s)"; done; done; done; echo "MEM_END $(date -u +%H:%M)"
