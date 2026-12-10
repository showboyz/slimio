# tabclose.py <win> : close my own Chrome window by closing its tabs one by one (click the tab, Cmd+W), for when the
# window's 닫기 버튼 is not in the tree. Since Chrome's 2026-12 update (vertical tabs) the tree has no window close
# button, and on a long page (the blog home) the tab strip itself falls past Orca's 1200-element limit, so the blog's
# 프롤로그 link is clicked first to get a short page. Only my tabs are closed: 네이버 블로그 pages and about:blank (what my
# scripts leave behind); any other tab that landed in my window stays, and so does the window then.
import sys, time, json
sys.argv, W = ['x'], sys.argv[1]
import tblfix as tf
tf.W = W
def alive():
    r = tf.sh('orca', 'computer', 'list-windows', '--app', 'com.google.Chrome', '--json')
    try: return any(str(w['id']) == W for w in json.loads(r.stdout).get('result', {}).get('windows', []))
    except Exception: return True
t = tf.tree()
if not tf.tabs(t):
    j = tf.idx(t, r'^link 프롤로그$')
    if j: tf.sh('orca', 'computer', 'click', '--app', 'com.google.Chrome', '--window-id', W, '--element-index', j, '--no-screenshot'); time.sleep(5)
for _ in range(6):
    if not alive(): break
    ts = tf.tabs()
    mine = [x for x in ts if tf.MINE in x[2] or x[2].startswith('about:blank')]
    if not mine: break
    tf.sh('orca', 'computer', 'click', '--app', 'com.google.Chrome', '--window-id', W, '--element-index', mine[0][0], '--no-screenshot'); time.sleep(1)
    pre = tf.leave_dialog()
    tf.k('hotkey', '--key', 'CmdOrCtrl+W'); time.sleep(2)
    if alive() and not tf.press(r'^버튼 나가기$') and not pre: tf.leave_dialog(press=True)
    time.sleep(1)
if alive(): print('kept window', W, 'for:', ' | '.join(x[2] for x in tf.tabs()) or '(no tabs read)')
else: print('window', W, 'closed')
