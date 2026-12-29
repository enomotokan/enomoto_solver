# LP 240 問を 2 本同時に流す (残りの問題を大きさの順に 1 つおきに分ける): bash lp240_2.sh <出力.jsonl> <python/ の写し> <作業の置き場> <秒> <枠の秒> [LP240_ARMS] [問題の名前を並べたファイル]
cd "$(dirname "$0")"; export LP240_ARMS=${6:-def,xo,hi}
mapfile -t P < <(python3 -c "
import json; from pathlib import Path
R = Path('../..'); [print(p) for p in sorted(json.load(open(R / 'analysis/rel240g_20261228/problems.json'))['all'], key=lambda p: (R / f'.miplib_cache/{p}.mps').stat().st_size)]")
[ -n "$7" ] && mapfile -t P < <(printf "%s\n" "${P[@]}" | grep -Fxf "$7")
A=(); B=(); i=0; for p in "${P[@]}"; do if ((i++ % 2)); then A+=("$p"); else B+=("$p"); fi; done
echo $$ > /dev/null; mkdir -p "$3/a" "$3/b"
python3 lp240.py "$1" "$2" "$3/a" "$4" "$5" "${A[@]}" & python3 lp240.py "$1" "$2" "$3/b" "$4" "$5" "${B[@]}"; wait
