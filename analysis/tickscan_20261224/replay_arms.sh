S=/tmp/claude-0/s/696821459100/scratchpad
one(){ a="$1"; m="$2"; [ "$a" = base ] && e="" || e="$a"; r=$(env $e ENOMOTO_REPLAY_MODE=$m timeout 200 bash $S/rp.sh | grep "REPLAY" ); echo "$a | $m | ${r:-時間切れ}"; }
export -f one; export S
for a in base ENOMOTO_SIMPLEX_GROW_TA=1 ENOMOTO_SIMPLEX_TINY_SKIP=1 ENOMOTO_SIMPLEX_HARRIS_WIDE=1 ENOMOTO_SIMPLEX_HARRIS2=1 ENOMOTO_SIMPLEX_BFRT_GROUP=gz ENOMOTO_SIMPLEX_HARRIS_D=1; do for m in warm nodse warm:3/1 warm:3/2 warm:2/3 warm:2/4 warm:1/5 warm:1/6; do echo "$a $m"; done; done | xargs -P 4 -L1 bash -c 'one $0 $1' > $S/med/arms.txt
sort $S/med/arms.txt
