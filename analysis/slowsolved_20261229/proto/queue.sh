# 案 1 の選び (q1: 3 腕)
A="def n=ENOMOTO_MIP_ROOTLPRND:n a=ENOMOTO_MIP_ROOTLPRND:a"
python3 run.py 1 3 q1 $A > out_q1_1t.txt 2>&1
python3 run.py 4 1 q1 $A > out_q1_4t.txt 2>&1
