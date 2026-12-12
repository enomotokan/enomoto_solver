#!/bin/bash
# 上限を越えた回の再現 (1 回ずつ順に)。python one.py 問題 スレッド 種 秒 札 [ENV=値 ...]
cd "$(dirname "$0")"
E="ENOMOTO_MIP_POLISH_STATS=v ENOMOTO_MIP_XPROF=1"
while read p th s tl; do
  [ -z "$p" ] && continue
  [ -f logs/log_${p}_t${th}_${tl}_def.out ] && continue
  python one.py $p $th $s $tl t${th}_${tl}_def $E
done <<LIST
snp-02-004-104 1 1 120
roi5alpha10n8 1 1 60
s250r10 1 1 60
neos-3402454-bohle 4 1 600
dano3_5 1 1 600
neos-4647030-tutaki 1 1 600
LIST
