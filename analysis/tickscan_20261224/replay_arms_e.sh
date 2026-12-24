S=/tmp/claude-0/s/696821459100/scratchpad
one(){ a="$1"; m="$2"; [ "$a" = base ] && e="" || e="${a//,/ }"; r=$(env $e ENOMOTO_REPLAY_MODE=$m timeout 200 bash $S/rp2.sh | grep "REPLAY" ); echo "$a | $m | ${r:-時間切れ}"; }
export -f one; export S
T=ENOMOTO_SIMPLEX_TINY_SKIP
for a in base $T=1 $T=e $T=1,ENOMOTO_T_SIMPLEX_TINY_ALPHA=1e-8 $T=1,ENOMOTO_T_SIMPLEX_TINY_ALPHA=1e-6; do for m in warm nodse warm:3/1 warm:3/2 warm:2/3 warm:2/4 warm:1/5 warm:1/6; do echo "$a $m"; done; done | xargs -P 4 -L1 bash -c 'one $0 $1' | sort > $S/med2/arms.txt; cat $S/med2/arms.txt
