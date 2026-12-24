#!/bin/bash
# habl.sh <札> <mps> <環境 k=v ...>: HiGHS を根だけ (ノード 1) で回す
W=/tmp/claude-0/s/287748669546/scratchpad; tag=$1; mps=$2; shift 2
printf 'threads = 1\nmip_max_nodes = 1\nmip_rel_gap = 0\nrandom_seed = %s\n' ${SEED:-1} > $W/hr/$tag.opt
env OPENBLAS_NUM_THREADS=1 "$@" timeout 150 $W/highs/HiGHS-1.16.1/build/bin/highs --options_file $W/hr/$tag.opt --time_limit ${TL:-60} $mps > $W/hr/$tag.log 2>&1
echo "$tag dual=$(grep -a 'Dual bound' $W/hr/$tag.log | awk '{print $3}') t=$(grep -a 'Timing' $W/hr/$tag.log | awk '{print $2}') mix=$(grep -a PATHCNT $W/hr/$tag.log | sed 's/.*mix //' | paste -sd+ | bc) len1=$(grep -a PATHCNT $W/hr/$tag.log | sed 's/.*len1 \([0-9]*\).*/\1/' | paste -sd+ | bc) len2+=$(grep -a PATHCNT $W/hr/$tag.log | awk '{s+=$7+$9+$11+$13}END{print s}') rev=$(grep -a PATHCNT $W/hr/$tag.log | awk '{s+=$15}END{print s}') rounds=$(grep -ac PATHCNT $W/hr/$tag.log)"
