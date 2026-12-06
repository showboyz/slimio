# wk2.py <win> <outdir> <guide-path>… : guide → tool detail for this week (Mon 00:00 KST → now) and last week to the
# same time. Read only. The overview counts pageviews only (an event=eq.X filter there gives 0 visitors), but on the
# events page the same filter should give the unique visitors who fired X — so every page here is an events page:
#   evf_<event>_<tw|lw>   events on guide pages (path contains /guides/), only <event>: its unique visitors
#   evg<n>, evg<n>_<event> one guide (path=eq.<guide>): all its events, then the unique visitors per event
#   evt_<tw|lw>           events outside guide pages (path does not contain /guides/), for comparison
#   jr                    the Journeys page as it opens (to learn its form for a later run)
# Run with wk_away.sh's pattern: WK=wk2.py bash wk_away.sh <outdir> <guide-path>…   HANDOFF 2-109.
import sys, os, time, re, datetime as dt
from urllib.parse import quote
sys.path.insert(0, '/Users/home/orca/projects/slimio/marketing/naver/editor')
import tblfix as tf
from tblfix_sched import go
tf.W = sys.argv[1]; out = sys.argv[2]; guides = sys.argv[3:]; os.makedirs(out, exist_ok=True)
U = 'https://cloud.umami.is/analytics/us/websites/ab53f00a-b92a-4d4d-aaf0-6b5329869de7'
ms = lambda d: int(d.timestamp() * 1000)
K = dt.timezone(dt.timedelta(hours=9)); now = dt.datetime.now(K)
mon = now.replace(hour=0, minute=0, second=0, microsecond=0) - dt.timedelta(days=now.weekday())
rg = lambda a, b: f'date=range:{ms(a)}:{ms(b)}'
tw, lw = rg(mon, now), rg(mon - dt.timedelta(days=7), now - dt.timedelta(days=7))
G = 'path=c.%2Fguides%2F'

def save(name, url, pat, after=None, n=20):
    if not tf.guard(): print('STOP owner busy', flush=True); sys.exit(2)
    go(url); tf.done(); t = ''
    for _ in range(n):
        time.sleep(1.5); t = tf.tree()
        if re.search(pat, t) and 'Loading' not in t: break
    time.sleep(3)
    for p in after or []:
        ok = tf.press(p); time.sleep(3)
        if not ok: print(name, 'no', p, flush=True)
    t = tf.tree(); open(os.path.join(out, name + '.txt'), 'w').write(t)
    m = re.search(r'Text: (Visitors[^\n]*)', t)
    print(name, 'saved', len(t), (m.group(1)[:120] if m else '') if re.search(pat, t) else 'PATTERN MISSING', flush=True)

E = r'Text: Visitors \S+'
CH = [r'^tab( \([^)]*\))? Chart']
EV = ('guide-read', 'guide-cta', 'tool-used', 'file-added', 'downloaded')
for w, r in (('tw', tw), ('lw', lw)):
    for e in EV:
        save(f'evf_{e}_{w}', f'{U}/events?{r}&{G}&event=eq.{e}', E, CH)
    save(f'evt_{w}', f'{U}/events?{r}&path=dnc.%2Fguides%2F', E, CH)
for n, g in enumerate(guides):
    p = 'path=eq.' + quote(g, safe='')
    save(f'evg{n}', f'{U}/events?{tw}&{p}', E, CH)
    for e in ('guide-cta', 'tool-used', 'downloaded'):
        save(f'evg{n}_{e}', f'{U}/events?{tw}&{p}&event=eq.{e}', E, CH)
save('jr', f'{U}/journeys?{tw}', r'Journey|Steps', n=12)
print('all saved', flush=True)
