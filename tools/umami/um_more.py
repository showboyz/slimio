# um_more.py <win> <outdir> : read only. Umami tables for the whole span (10/1 → now), 20 rows each: pages, referrers,
# entry pages, channels. The overview's tables show two rows in the window tree, even read on their own with
# get-app-state --element-index; each table's 'More' button opens a view with 20 rows, which is what this saves.
# The events page has no More button. Written 2026-12-17 (HANDOFF 2-117). Run: WK=um_more.py bash wk_away.sh <outdir>
import sys, os, time, re, datetime as dt
sys.path.insert(0, '/Users/home/orca/projects/slimio/marketing/naver/editor')
import tblfix as tf
from tblfix_sched import go
tf.W = sys.argv[1]; out = sys.argv[2]; os.makedirs(out, exist_ok=True)
U = 'https://cloud.umami.is/analytics/us/websites/ab53f00a-b92a-4d4d-aaf0-6b5329869de7'
K = dt.timezone(dt.timedelta(hours=9)); now = dt.datetime.now(K)
ms = lambda d: int(d.timestamp() * 1000)
whole = f'date=range:{ms(dt.datetime(2026, 10, 1, tzinfo=K))}:{ms(now)}'
SPANS = [('', whole)]
if os.environ.get('WK_MON'):   # 2026-12-28: WK_MON=2026-12-21 → that week (_tw) and the week before (_lw), Mon–Sun KST
    m0 = dt.datetime.fromisoformat(os.environ['WK_MON']).replace(tzinfo=K); wk = dt.timedelta(days=7)
    SPANS = [('_tw', f'date=range:{ms(m0)}:{ms(m0 + wk) - 1000}'), ('_lw', f'date=range:{ms(m0 - wk)}:{ms(m0) - 1000}')]
def load():
    go(f'{U}?{whole}'); tf.done()
    for _ in range(20):
        time.sleep(1.5); t = tf.tree()
        if re.search(r'Text: Visitors \S+', t): break
    time.sleep(3); return tf.tree()
for (suf, whole), (name, k, toggle) in [(s, n) for s in SPANS for n in (
        ('um_more_pages', 0, None), ('um_more_ref', 1, None),
        ('um_more_entry', 0, r'^전환 버튼 Entry page'), ('um_more_channels', 1, r'^전환 버튼 Channels'))]:
    name += suf
    if not tf.guard(): print('STOP owner busy', flush=True); sys.exit(2)
    t = load()
    if toggle: tf.press(toggle); tf.done(); time.sleep(4); t = tf.tree()
    ids = re.findall(r'^\s*(\d+) 버튼 More\s*$', t, re.M)
    if len(ids) <= k: print(name, 'no More', flush=True); continue
    tf.sh('orca', 'computer', 'click', '--app', 'com.google.Chrome', '--window-id', tf.W, '--element-index', ids[k], '--no-screenshot')
    tf.done(); time.sleep(6); t = tf.tree(); open(f'{out}/{name}.txt', 'w').write(t)
    print(name, 'saved', len(re.findall(r' 행 ', t)) - 1, 'rows', flush=True)
print('um_more done', flush=True)
