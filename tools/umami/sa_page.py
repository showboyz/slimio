# sa_page.py <win> <outdir> <url> [<url>…] : read only. Opens each URL in my own window and saves its tree to
# <outdir>/page_<n>.txt (and prints the lines that look like fields, buttons and messages), so a form can be looked at
# before anything is typed into it. Stops at a login page (never logs in). Run: WK=sa_page.py bash wk_away.sh <outdir> <url>…
# Written 2026-12-10 for the Naver Search Advisor RSS submission (HANDOFF 2-114).
import sys, os, time, re
sys.path.insert(0, '/Users/home/orca/projects/slimio/marketing/naver/editor')
import tblfix as tf
from tblfix_sched import go
tf.W = sys.argv[1]; out = sys.argv[2]; urls = sys.argv[3:]; os.makedirs(out, exist_ok=True)
for n, u in enumerate(urls, 1):
    if not tf.guard(): print('STOP owner busy', flush=True); sys.exit(2)
    go(u); tf.done(); t = ''
    for _ in range(20):
        time.sleep(1.5); t = tf.tree()
        if 'Loading' not in t and len(t) > 2000: break
    time.sleep(2); t = tf.tree()
    open(f'{out}/page_{n}.txt', 'w').write(t)
    if re.search(r'nid\.naver\.com|로그인 상태 유지|아이디 또는 전화번호', t):
        print(f'{n} LOGIN PAGE — stopped (not logging in)', flush=True); sys.exit(3)
    keep = [l.strip() for l in t.splitlines() if re.search(r'텍스트 필드|버튼|RSS|rss|제출|요청|오류|확인|등록', l)]
    print(f'--- {n} {u} ({len(t.splitlines())} lines)'); print('\n'.join(keep[:80]), flush=True)
