#!/bin/bash
# wk_away.sh <outdir> [args…] : like um_away.sh, but runs wk.py (this week's site numbers) in my own window; WK=wk2.py
# runs another script with the same arguments. At the end the window goes to about:blank before it is closed: on 12/6
# the blog page's tree passed Orca's 1200-element limit and win_close.sh could not see the window's 닫기 버튼.
E=/Users/home/orca/projects/slimio/marketing/naver/editor
D=$(cd "$(dirname "$0")" && pwd)
export PATH="$E/bin:$PATH"   # Orca 1.4.274 prints English role names; bin/orca turns them back into Korean (axko.py)
out=$1; shift; mkdir -p "$out"
B=${TMPDIR:-/tmp}/slimio_um_clipboard
wins() { orca computer list-windows --app com.google.Chrome --json | python3 -c "import sys,json; d=json.load(sys.stdin); r=d.get('result',d); print(' '.join(str(w['id']) for w in r.get('windows',[])))"; }
until bash $E/guard.sh >/dev/null; do sleep 30; done
echo "owner away $(date +%H:%M:%S)"
osascript -l JavaScript $E/clipsave.js $B || { echo "FAIL clipboard backup"; exit 1; }
before=" $(wins) "
open -na "Google Chrome" --args --new-window https://blog.naver.com/todayz777
sleep 8
# 2026-12-17: take the tallest new window, as sched_run.sh does since 12/10 (the new-window call can also bring up a
# 115-px-high empty Chrome window that is not mine).
W=$(orca computer list-windows --app com.google.Chrome --json | python3 -c "
import sys,json; d=json.load(sys.stdin); r=d.get('result',d); old=set(sys.argv[1].split())
new=[w for w in r.get('windows',[]) if str(w['id']) not in old and w.get('height',0)>=400]
print(max(new,key=lambda w:w['height'])['id'] if new else '')" "$before")
[ -n "$W" ] || { echo "FAIL no new window"; osascript -l JavaScript $E/cliprestore.js $B; exit 1; }
echo "window $W"
bash $E/guard.sh done
python3 $D/${WK:-wk.py} $W "$out" "$@" || echo "${WK:-wk.py} stopped (exit $?)"
(cd $E && python3 -c "
import tblfix as tf, time
from tblfix_sched import go
tf.W = '$W'
if not tf.guard(): print('WINDOW $W left open (owner busy)'); raise SystemExit
if len(tf.tabs()) != 1: print('other tabs in $W:', [x[2] for x in tf.tabs()]); go('https://blog.naver.com/todayz777'); tf.done(); time.sleep(4); raise SystemExit
go('about:blank'); tf.done(); time.sleep(2)
tf.press(r'^닫기 버튼$'); time.sleep(2)
print('window $W closed' if '$W' not in tf.windows() else 'CHECK window $W still open')
")
case " $(wins) " in *" $W "*) bash $E/guard.sh >/dev/null && { bash $E/win_close.sh $W; bash $E/guard.sh done; } || echo "WINDOW $W left open (owner came back)";; esac
osascript -l JavaScript $E/cliprestore.js $B
