S=/tmp/claude-0/s/646460386404/scratchpad; bash $S/bt2.sh || exit 1; cd $S; rm -f ft_*.jsonl
T=ENOMOTO_MIP_DEBUG_TREE_RST=25,ENOMOTO_MIP_TREE_RESTART=force,ENOMOTO_MIP_TREE_RESTART_GUARD=x
N=ENOMOTO_MIP_DEBUG_HIDE_SOL=raw,ENOMOTO_MIP_HYBRID=0,ENOMOTO_MIP_LCGNODE=0,ENOMOTO_MIP_LCGBANK=0,ENOMOTO_MIP_ROOTLCG=0,ENOMOTO_MIP_PRECHAIN=0,ENOMOTO_MIP_PRELCG=0,ENOMOTO_MIP_LCGTHREAD=0
B=ENOMOTO_MIP_SYMCUT=1t,ENOMOTO_MIP_SYMFIXW=1
python3 fchk.py ft_n25.jsonl ftrue.jsonl st2h 1 3 2.5 $T,$N,$B $(cat fl) & python3 fchk.py ft_n95.jsonl ftrue.jsonl st2h 1 2 9.5 $T,$N,$B $(cat fl) & python3 fchk.py ft_n6.jsonl ftrue.jsonl st2h 1 1 6.5 ${T/=25/=8},$N,$B $(cat fl) & python3 fchk.py ft_nyz.jsonl ftrue.jsonl st2h 1 1 2.5 $T,$N,$B $(cat fl2 | head -150) & wait
python3 fchk.py ft_n4.jsonl ftrue.jsonl st2h 4 1 6.5 $T,$N,$B $(cat fl)
python3 fsum.py ft_n25 ft_n6 ft_n95 ft_nyz ft_n4; echo FT2DONE
