# 1t の突き合わせ: 根と木の再スタートを強制 (暫定解があるとき木の再スタートが動く)
S=/tmp/claude-0/s/646460386404/scratchpad; cd $S; v=st3
eval "$(grep -E '^(R|T|run\(\))' fxrun.sh)"; U="ENOMOTO_MIP_SYMCUT=1t ENOMOTO_MIP_SYMFIXW=1"; :
run ut1 1 0 "$T $U" cxmf "$S/cx/*.mps" & run ut2 1 1 "$T $U" mftrue & run ut3 1 2 "$T $U ENOMOTO_MIP_DROPFIXED_CARRY=1" cxtmf "$S/cx/*.mps" & wait
run ut4 4 1 "$T $U" cxmf "$S/cx/*.mps"; run ut5 4 2 "$T $U"; run ut6 1 5 "$T $U" mftrue "$S/mf/*.mps"; run ut7 4 6 "$T $U" mftrue "$S/mf/*.mps"
python3 fxsum.py ut1 ut2 ut3 ut4 ut5 ut6 ut7; echo TALLDONE
