n(){ zcat $1 | grep -E "^MIP: cut (round|loop)|^MIP: restart|incumbent|FACEEFF|probe|CUTFLAT" | sed -E 's/[0-9]+\.[0-9]+s//g; s/\([^()]*s\)//g; s/[0-9.]+e[0-9]+ ticks//g; s/rate [0-9.e+-]+\/s.*average [0-9.e+-]+\/s/rate R/; s/probe work [0-9.]+/probe work W/'; }
for p in nw04 eil33-2 drayage-100-23 neos-960392 fiber mzzv42z physiciansched6-2 binkar10_1 timtab1; do for a in def ab1; do
 echo "== $p $a"; for r in 2 3 4; do diff <(n rep_${a}_r1_${p}_s1_t4_ours.log.gz) <(n rep_${a}_r${r}_${p}_s1_t4_ours.log.gz) | grep -m2 "^[<>]" | cut -c1-150; done; done; done
