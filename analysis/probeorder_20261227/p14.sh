# HiGHS の順を当方の順に替えると列が 5% 以上増えた 14 問の、全部の解き (1T・種 1・60 秒、1 本ずつ): bash p14.sh <版の置き場>
for p in 30n20b8 app1-1 cryptanalysiskb128n5obj14 cryptanalysiskb128n5obj16 decomp2 dws008-01 highschool1-aigio k1mushroom lectsched-5-obj neos-3216931-puriri physiciansched3-3 physiciansched6-2 rocI-4-11 rocII-5-11; do
for a in 0_bm h_bm hu_bma; do python3 run.py $1 $p 1 1 60 ours p14_$a ENOMOTO_MIP_PRBORD=${a%_*} ENOMOTO_MIP_PRBENUM=${a#*_}; done; done
