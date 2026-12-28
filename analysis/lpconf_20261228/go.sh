python3 run.py $1 res.jsonl 3 > $2 2>&1; echo "rc $?"; tail -2 $2
