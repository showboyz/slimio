#!/bin/bash
# ts_away.sh "<script> <args…>" … : the whole Tistory round in one go, for when nobody has a window open for it.
# Waits until the owner is away (guard.sh), backs up the clipboard, opens my own Chrome window on the Naver blog (so
# tblfix/win_close see a tab of mine), runs the jobs with trun.sh (e.g. "tnew.py 27-stamp-background.html 2026-12-01 08"),
# then takes the tab to about:blank, closes the window with win_close.sh and restores the clipboard.
# TS_WIN=<id> reuses a window of mine that a stopped run left open instead of opening a new one.
T=$(cd "$(dirname "$0")" && pwd); E=$T/../naver/editor
export PATH="$E/bin:$PATH"   # Orca prints English role names; bin/orca turns them back into Korean (axko.py)
B=${TMPDIR:-/tmp}/slimio_ts_clipboard
wins() { orca computer list-windows --app com.google.Chrome --json | python3 -c "import sys,json; d=json.load(sys.stdin); r=d.get('result',d); print(' '.join(str(w['id']) for w in r.get('windows',[])))"; }
until bash $E/guard.sh >/dev/null; do sleep 30; done
echo "owner away $(date +%H:%M:%S)"
osascript -l JavaScript $E/clipsave.js $B || { echo "FAIL clipboard backup"; exit 1; }
if [ -n "$TS_WIN" ]; then   # TS_WIN=<id>: carry on in my window that an earlier run left open (e.g. "… from-panel")
  W=$TS_WIN; wins | tr ' ' '\n' | grep -qx "$W" || { echo "FAIL window $W is gone"; osascript -l JavaScript $E/cliprestore.js $B; exit 1; }
else
  before=" $(wins) "
  open -na "Google Chrome" --args --new-window https://blog.naver.com/todayz777
  sleep 8
  # 2026-12-10: a 115-px-high empty Chrome window can appear with mine; take the tallest new window (sched_run.sh too)
  W=$(orca computer list-windows --app com.google.Chrome --json | python3 -c "
import sys,json; d=json.load(sys.stdin); r=d.get('result',d); old=set(sys.argv[1].split())
new=[w for w in r.get('windows',[]) if str(w['id']) not in old and w.get('height',0)>=400]
print(max(new,key=lambda w:w['height'])['id'] if new else '')" "$before")
  [ -n "$W" ] || { echo "FAIL no new window"; osascript -l JavaScript $E/cliprestore.js $B; exit 1; }
fi
echo "window $W"
bash $E/guard.sh done
bash $T/trun.sh $W "$@"; rc=$?
(cd $E && python3 -c "
import tblfix as tf, time
from tblfix_sched import go
tf.W = '$W'
if tf.guard(): go('about:blank'); tf.done(); time.sleep(3)   # a short page: win_close.sh then finds the tabs
")
bash $E/guard.sh >/dev/null && { bash $E/win_close.sh $W; bash $E/guard.sh done; } || echo "WINDOW $W left open (owner came back)"
osascript -l JavaScript $E/cliprestore.js $B
exit $rc
