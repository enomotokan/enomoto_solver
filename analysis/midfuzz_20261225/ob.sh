#!/bin/bash
# OBJUB (WIDECOEF の試作) の腕を順に回す: bash ob.sh 腕... (腕: base / ib (ENOMOTO_MIP_IMPLBTOL=1) / dw (DWBOUND=1h) / acfix (HO4_ACFIX=d) / dstk (DUALSTACK=gica) / errens (ERRENS=ra + SUBSTOP=1) / dropc (DROPFIXED_CARRY=1) / pbaw・pbr・pbawr (POOLBACK=aw・r・awr) / sc・sct・scf・sctf (SYMCUT=1・1t、f は SYMFIXW=1 を足す) / tp0 (TICKPAR=0、既定 abc の前の形) / acn / an / acnl / kcn / acnC。末尾の A は ENOMOTO_T_MIP_OBJUB_C_ALL=1 を足す (解が良くなるたびに再スタート))
# 問題: mmx 20・mmo 30 (/home/user/mf_mps4) と pcmax・rcmax 各 30 (/home/user/mf_mps)。4T、種 0、60 秒、ジッター 1,20
D=$(cd "$(dirname "$0")" && pwd)
P=$(ls /home/user/mf_mps4/*.mps /home/user/mf_mps/pcmax_*.mps /home/user/mf_mps/rcmax_*.mps); O=ob; TR=trueob
# SET=m なら目的が 2 列以上の 150 問 (旧 9 型・新 6 型の各 10 問、truem_JJTM.jsonl)。出力は obm_腕_JJTM.jsonl
if [ "$SET" = m ]; then P=$(python3 -c "import json;print(' '.join(('/home/user/mf_mps3/' if json.loads(l)['name'].split('_')[0] in ('bpc','bpo','bpi','bpp','mkpd','cfls') else '/home/user/mf_mps/')+json.loads(l)['name']+'.mps' for l in open('$D/truem_JJTM.jsonl')))"); O=obm; TR=truem
  export MF_TRUE_EXTRA=$D/../packalns_20261225/bp_true.json,$D/bpx_JJTM.json,$D/long_JJTM.json; fi
# SET=p なら pcmax 30 問だけ (出力は obp_腕_JJTM.jsonl)。TH でスレッド数 (既定 4)、SUF で出力名の末尾 (例 _a94b) を変える
if [ "$SET" = p ]; then P=$(ls /home/user/mf_mps/pcmax_*.mps); O=obp; fi
# SET=pb なら固定費の型 80 問 (fcnf・cfl 各 30 と cfls 20、truepb_JJTM.jsonl、POOLBACK の検査用)。出力は obpb_腕_JJTM.jsonl
if [ "$SET" = pb ]; then P=$(ls /home/user/mf_mps/fcnf_*.mps /home/user/mf_mps/cfl_*.mps /home/user/mf_mps3/cfls_*.mps); O=obpb; TR=truepb; fi
# SET=sym なら対称で再スタートする 72 問 (先端 eee3b55873 の 4T 揺らぎで symrestart が出た問題、truesym_JJTM.jsonl、SYMCUT・SYMFIXW の検査用)。出力は obsym_腕_JJTM.jsonl
if [ "$SET" = sym ]; then P=$(python3 -c "import json,os;print(' '.join(next(d+n+'.mps' for d in ('/home/user/mf_mps/','/home/user/mf_mps3/') if os.path.exists(d+n+'.mps')) for n in (json.loads(l)['name'] for l in open('$D/truesym_JJTM.jsonl'))))"); O=obsym; TR=truesym
  export MF_TRUE_EXTRA=$D/../packalns_20261225/bp_true.json,$D/bpx_JJTM.json,$D/long_JJTM.json; fi
# SET=symr なら輪の対称のナップサック 48 問 (/home/user/mf_mps7、gen.py の symr、真値は初回に HiGHS で truesymr_JJTM.jsonl に作る)。出力は obsymr_腕_JJTM.jsonl
if [ "$SET" = symr ]; then P=$(ls /home/user/mf_mps7/symr_*.mps); O=obsymr; TR=truesymr; fi
# 腕の頭の f (fbase・fsc・fsct・fscf・fsctf) は、根と木の再スタートを強制する (memtree の symcut/fxrun.sh の T と同じ)
FR="ENOMOTO_MIP_ROOTRESTART2=none ENOMOTO_T_MIP_RESTART_FIRST_FAC=0.0000001 ENOMOTO_T_MIP_TREE_RESTART_FIRST=2 ENOMOTO_T_MIP_TREE_RESTART_EVERY=1 ENOMOTO_MIP_TREE_RESTART=force ENOMOTO_MIP_TREE_RESTART_GUARD=x"
TH=${TH:-4}
for a in "$@"; do
  b=$a; X=""; case $a in fbase|fsc|fsct|fscf|fsctf) b=${a#f}; X="$FR";; esac
  case $b in base) E="";; ib) E="ENOMOTO_MIP_IMPLBTOL=1 ENOMOTO_MIP_IMPLBTOL_LOG=1";;
    dw) E="ENOMOTO_MIP_DWBOUND=1h";; acfix) E="ENOMOTO_MIP_HO4_ACFIX=d";; dstk) E="ENOMOTO_MIP_DUALSTACK=gica";;
    errens) E="ENOMOTO_MIP_ERRENS=ra ENOMOTO_MIP_SUBSTOP=1";; dropc) E="ENOMOTO_MIP_DROPFIXED_CARRY=1";; pb*) E="ENOMOTO_MIP_POOLBACK=${a#pb}";; tp0) E="ENOMOTO_MIP_TICKPAR=0";; sc) E="ENOMOTO_MIP_SYMCUT=1";; sct) E="ENOMOTO_MIP_SYMCUT=1t";; scf) E="ENOMOTO_MIP_SYMCUT=1 ENOMOTO_MIP_SYMFIXW=1";; sctf) E="ENOMOTO_MIP_SYMCUT=1t ENOMOTO_MIP_SYMFIXW=1";; *A) E="ENOMOTO_MIP_OBJUB=${a%A} ENOMOTO_T_MIP_OBJUB_C_ALL=1";; *) E="ENOMOTO_MIP_OBJUB=$a";; esac
  E="$X $E"
  J="ENOMOTO_T_MIP_JITTER=1,20"; [ "$TH" = 1 ] && [ -n "$NOJIT1" ] && J=""  # NOJIT1=1 なら 1T は揺らぎ無し
  MF_ENV="$J $E" MF_LOG=1 OPENBLAS_NUM_THREADS=1 PYTHONPATH=${PYP:-/home/user/es_fx/python} \
    python3 $D/run.py $D/${O}_${a}${SUF}_${TH}T_JJTM.jsonl $D/${TR}_JJTM.jsonl $TH 0 60 $P
done
