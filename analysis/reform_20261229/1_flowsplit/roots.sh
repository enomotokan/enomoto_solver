# roots.sh 種 秒 並列 名前...: 根のループの終わりの前後の下界
S=/tmp/claude-0/s/108285539894/scratchpad; sd=$1; tl=$2; P=$3; shift 3
printf "%s\n" "$@" | xargs -P $P -I{} bash -c 'bash '$S'/r3.sh root{} $(ls /home/user/enomoto_solver/.miplib_cache/{}.mps* | head -1) '$tl' 1 '$sd' ENOMOTO_MIP_FLOWSPLIT=1ev > '$S'/root_{}_'$sd'.out 2>&1; L=$(ls '$S'/log3_root{}_{}*_'$sd'.txt | head -1); echo "{} s'$sd' $(grep "FLOWSPLIT: before\|a FLOWSPLIT cut" $L | cut -c6-300 | tail -2 | tr "\n" " ")"'
