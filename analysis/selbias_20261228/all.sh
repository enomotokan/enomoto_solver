cd "$(dirname "$0")"; L=/tmp/claude-0/s/787853446234/scratchpad; [ -f problems.json ] || python3 scan.py 3 >> $L/scan.log 2>&1
tail -2 $L/scan.log; python3 -c "import json;p=json.load(open('problems.json'));print(len(p),p)"
