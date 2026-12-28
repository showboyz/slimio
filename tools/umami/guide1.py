# guide1.py <win> <outdir> <guide-path> [YYYY-MM-DD …] : one guide's visitors and how many of them used its tool, for
# whole past weeks (Mon 00:00 → Sun 23:59:59 KST, one per date given; default: last week). Read only.
#   ov_<mon>          overview filtered to the guide (path=eq.): visitors, and where they came from
#   ev_<mon>          the guide's events (Event/Count table)
#   ev_<mon>_<event>  the same page with event=eq.<event>: the unique visitors who fired it on that guide
# Event-filtered overviews give 0 visitors (the overview counts pageviews only), so the per-event counts come from the
# events page (HANDOFF 2-109). Run with WK=guide1.py bash wk_away.sh <outdir> <guide-path> [dates].
# Written 2026-12-28 for the owner's question "운전면허 가이드는 우리 서비스를 이용할 게 없는 거 아니야?" (HANDOFF 2-122).
import sys, os, time, re, datetime as dt
from urllib.parse import quote
sys.path.insert(0, '/Users/home/orca/projects/slimio/marketing/naver/editor')
import tblfix as tf
from tblfix_sched import go
tf.W = sys.argv[1]; out = sys.argv[2]; guide = sys.argv[3]; os.makedirs(out, exist_ok=True)
U = 'https://cloud.umami.is/analytics/us/websites/ab53f00a-b92a-4d4d-aaf0-6b5329869de7'
K = dt.timezone(dt.timedelta(hours=9)); now = dt.datetime.now(K)
ms = lambda d: int(d.timestamp() * 1000)
last_mon = now.replace(hour=0, minute=0, second=0, microsecond=0) - dt.timedelta(days=now.weekday() + 7)
mons = [dt.datetime.fromisoformat(d).replace(tzinfo=K) for d in sys.argv[4:]] or [last_mon]
P = 'path=eq.' + quote(guide, safe='')

def save(name, url, pat, n=20):
    if not tf.guard(): print('STOP owner busy', flush=True); sys.exit(2)
    go(url); tf.done(); t = ''
    for _ in range(n):
        time.sleep(1.5); t = tf.tree()
        if re.search(pat, t) and 'Loading' not in t: break
    time.sleep(3); t = tf.tree(); open(os.path.join(out, name + '.txt'), 'w').write(t)
    m = re.search(r'Text: (Visitors[^\n]*)', t)
    print(name, 'saved', len(t), (m.group(1)[:120] if m else '') if re.search(pat, t) else 'PATTERN MISSING', flush=True)

V = r'Text: Visitors \S+'
for mon in mons:
    r = f'date=range:{ms(mon)}:{ms(mon + dt.timedelta(days=7, seconds=-1))}'; k = mon.strftime('%m%d')
    save(f'ov_{k}', f'{U}?{r}&{P}', V)
    save(f'ev_{k}', f'{U}/events?{r}&{P}', V)
    for e in ('guide-read', 'guide-cta', 'file-added', 'tool-used', 'downloaded'):
        save(f'ev_{k}_{e}', f'{U}/events?{r}&{P}&event=eq.{e}', V)
print('all saved', flush=True)
