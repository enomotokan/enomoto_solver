# 直し ORBGONE の切 (0)・入 (1) を同じ種で交互に: bash cmp.sh "<種>"
cd "$(dirname "$0")"
for s in $1; do A="0 1"; [ $((s % 2)) = 0 ] && A="1 0"
for a in $A; do bash loop.sh gone$a 4 $s ENOMOTO_MIP_ORBGONE=$a; done; done
