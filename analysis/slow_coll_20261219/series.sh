#!/bin/bash
# 種 1〜3 の比べを順に回し、1 行ずつ seeds.txt に足す。済んだ組 (seeds.txt に同じ頭の行がある) は飛ばす (timeout で止まっても続きから)
# 使い方: bash series.sh 腕の名前 [ENV=値 ...]   腕: bis (/home/user/es_bis に今入っている版、BISREV に名前)・tip (/home/user/es_tip の既定)・v021 (es_coll の .v021env)・coll (es_coll = 1219e19da)
D=$(dirname "$(readlink -f "$0")"); arm=$1; shift
for S in ${SEEDS:-1 2 3}; do
  key="s$S${TH:+ t$TH} $arm${BISREV:+@$BISREV} [$*]"
  grep -qF "$key ||" $D/seeds.txt 2>/dev/null && continue
  case $arm in
    tip) line=$(WT=/home/user/es_tip S=$S bash $D/rootcmp.sh "$@") ;;
    v021) line=$(WT=/home/user/es_coll ARM=v021 S=$S bash $D/rootcmp.sh "$@") ;;
    bis) line=$(WT=/home/user/es_bis PYP=/home/user/es_bis/python S=$S bash $D/rootcmp.sh "$@") ;;
    main) line=$(WT=/home/user/enomoto_solver S=$S bash $D/rootcmp.sh "$@") ;;
    coll) line=$(WT=/home/user/es_coll PYP=/home/user/es_coll/python S=$S bash $D/rootcmp.sh "$@") ;;
  esac
  echo "$key || $line" >> $D/seeds.txt
  tail -1 $D/seeds.txt
done
