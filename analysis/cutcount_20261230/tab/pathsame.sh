#!/bin/bash
# 診断を切った新しい版が、変更前の版と同じ道筋か: bash pathsame.sh 変更前の python 新しい python 問題... (1T・種 1・節点 200・手間の数えを含むログの、時間以外の行を比べる)
export R=$(cd "$(dirname "$0")/../../.." && pwd) A=$1 B=$2; shift 2
one(){ t=$(mktemp -d); for v in A B; do (cd /; PYTHONPATH=${!v} OPENBLAS_NUM_THREADS=1 ENOMOTO_T_MIP_SEED=1 ENOMOTO_MIP_NODE_LIMIT=200 ENOMOTO_MIP_LOG=1 timeout 100 python3 $R/analysis/rel240g_20261228/worker.py ours $R/.miplib_cache/$1.mps 50 1 1e-4 2>$t/$v.err | sed 's/"time": [0-9.e-]*//;s/"first": [0-9.e-]*//' > $t/$v.out); grep -E "cut round|nodes|root" $t/$v.err | sed -E 's/_secs [0-9.]+//g;s/[0-9.]+ ?(s|ms|秒)\b//g' > $t/$v.l; done
 cmp -s $t/A.out $t/B.out && r=同じ || r=違う; cmp -s $t/A.l $t/B.l && l=同じ || l=違う; echo "$1 結果 $r ログ $l ($(wc -l < $t/A.l) 行) $(head -c 160 $t/A.out)"; [ "$r$l" = 同じ同じ ] && rm -r $t || echo "  $t"; }
export -f one; printf '%s\n' "$@" | xargs -P ${PAR:-4} -I{} bash -c 'one {}'
