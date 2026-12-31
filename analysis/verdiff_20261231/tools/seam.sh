# 切れ目で止め、commit・push して再開: seam.sh "件名" [組。空なら再開しない]
cd /home/user/enomoto_solver; touch /home/user/vd/STOP; while pgrep -f "^python3 .*vdrun.py" >/dev/null; do sleep 2; done; rm -f /home/user/vd/STOP
cp /home/user/vd/runs.jsonl analysis/verdiff_20261231/; git add -A analysis/verdiff_20261231; git -c user.name=Claude -c user.email=noreply@anthropic.com commit -qm "$1

Co-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>
Claude-Session: https://claude.ai/code/session_01HrNYnGNKDYUHKTXiGwN12p"; bash scripts/push_checked.sh ccr-1beed81b-ex0uhq 2>&1 | tail -1
T=/home/user/enomoto_solver/analysis/verdiff_20261231/tools/vdrun.py
[ -n "$2" ] && nohup setsid bash -c "python3 $T 1 && python3 $T 2" >> /home/user/vd/run.log 2>&1 &
sleep 2; git status -sb | head -3
