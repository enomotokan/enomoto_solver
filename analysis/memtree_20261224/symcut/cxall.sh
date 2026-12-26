S=/tmp/claude-0/s/646460386404/scratchpad; cd $S; rm -f bx_y*
for m in 1.5 4.5; do python3 boxchk.py bx_y$m.jsonl cxtrue.jsonl sf1h 4 $m ENOMOTO_MIP_DEBUG_HIDE_SOL=1 $S/cx/*.mps; done; python3 boxsum.py bx_y1.5 bx_y4.5
eval "$(grep -E '^(R|T|run\(\))' czrun.sh)"; v=sf1; W="ENOMOTO_MIP_SYMFIXW=1"; rm -f cxmf.jsonl
run xw1 1 0 "$R $W" cxmf "$S/cx/*.mps"; run xt1 1 2 "$T $W" cxmf "$S/cx/*.mps" & run xc1 1 3 "$R $W ENOMOTO_MIP_DROPFIXED_CARRY=1" cxmf "$S/cx/*.mps" & wait
run xw4 4 1 "$R $W" cxmf "$S/cx/*.mps"
python3 fxsum.py xw1 xt1 xc1 xw4; echo CXDONE
