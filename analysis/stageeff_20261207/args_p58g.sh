# g を既定にした後の P58: 58 問 × 1T・4T × 種 1 × def (= g)・off (=0、前の形)。TL=60、OUT=res_p58g.jsonl
for p in $(tr ' ' '\n' < ../bigbound_20261207/runp58.cmd | cut -d: -f1 | sort -u); do
  for th in 1 4; do for tag in def off; do echo "$p:$th:1:$tag"; done; done
done
