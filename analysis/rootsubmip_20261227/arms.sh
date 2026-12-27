# 同じ部分問題 (HiGHS が最初の解を出したもの) を、当方のサブ MIP として、入れ子の枠を 1 つずつ HiGHS に近づけて解く (既存のつまみだけ)
S=/tmp/claude-0/s/453630643649/scratchpad
W1="ENOMOTO_MIP_RENS_MAX_DEPTH=1000 ENOMOTO_T_MIP_SUBMIP_RENS_DEPTH=1000"                       # 深さの上限を外す
W2="$W1 ENOMOTO_T_MIP_SUBMIP_RENS_NODES_MULT=0.4 ENOMOTO_T_MIP_SUBMIP_RENS_TIME_FRAC=1 ENOMOTO_T_MIP_SUBMIP_RENS_TIME_MAX=1e9"  # + 入れ子 200 ノード・時間は残り
W3="$W2 ENOMOTO_T_MIP_SUBMIP_HC_CUT_ROUNDS=5"                                                   # + サブ MIP の根のカット 5 ラウンド
N3="ENOMOTO_T_MIP_SUBMIP_RENS_NODES_MULT=0.4 ENOMOTO_T_MIP_SUBMIP_RENS_TIME_FRAC=1 ENOMOTO_T_MIP_SUBMIP_RENS_TIME_MAX=1e9 ENOMOTO_T_MIP_SUBMIP_HC_CUT_ROUNDS=5"  # W3 から深さだけ戻す
for d in cm cm2 do2 ir1; do for a in W1 W2 W3 N3; do
 bash $S/our.sh $S/hd_$d/h1.mps 200 a${a}_$d ENOMOTO_MIP_DEBUG_AS_SUBMIP=1 ENOMOTO_MIP_SUBMIP_VERBOSE=1 ${!a}
done; done
