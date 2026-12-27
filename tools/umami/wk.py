# wk.py <win> <outdir> [gsc] : this week's site numbers, read only. Saves each page's tree to <outdir>/<name>.txt.
#   Umami overviews: this week (Mon 00:00 KST → now) and last week to the same time, each day, the Entry page tab;
#   Umami events (Chart tab) for the whole site and for guide pages;
#   guide funnel: overviews filtered to guide pages (path contains /guides/) and to the visitors who fired
#   guide-cta / guide-read / tool-used / downloaded there, plus where tool-used / downloaded / file-added / error fire.
#   With 'gsc': GSC performance, last 7 days (todays777 is /u/0/).
# Run through wk_away.sh (waits for the owner to be away, opens and closes my own window, keeps the clipboard).
# Rewritten 2026-12-06 from the 11/28 scratchpad version (scratchpad was cleared on 12/3); HANDOFF 2-101, 2-109.
import sys, os, time, re, datetime as dt
sys.path.insert(0, '/Users/home/orca/projects/slimio/marketing/naver/editor')
import tblfix as tf
from tblfix_sched import go
tf.W = sys.argv[1]; out = sys.argv[2]; os.makedirs(out, exist_ok=True)
U = 'https://cloud.umami.is/analytics/us/websites/ab53f00a-b92a-4d4d-aaf0-6b5329869de7'
ms = lambda d: int(d.timestamp() * 1000)
K = dt.timezone(dt.timedelta(hours=9)); now = dt.datetime.now(K)
mon = now.replace(hour=0, minute=0, second=0, microsecond=0) - dt.timedelta(days=now.weekday())
if os.environ.get('WK_MON'):   # a whole past week instead (2026-12-28): WK_MON=2026-12-21 → Mon 00:00 … Sun 23:59:59 KST
    mon = dt.datetime.fromisoformat(os.environ['WK_MON']).replace(tzinfo=K); now = mon + dt.timedelta(days=7, seconds=-1)
rg = lambda a, b: f'date=range:{ms(a)}:{ms(b)}'
tw, lw = rg(mon, now), rg(mon - dt.timedelta(days=7), now - dt.timedelta(days=7))
G = 'path=c.%2Fguides%2F'      # guide pages, KO and EN
ev = lambda e: f'event=eq.{e}'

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

V = r'Text: Visitors \S+'
ENTRY = [r'^(tab|전환 버튼)[^\n]* Entry page']   # 12/28: Umami's tabs now read '전환 버튼 Entry page, Value: 0'
CH = [r'^(tab|전환 버튼)( \([^)]*\))? Chart']   # 12/28: no Chart tab any more; the Event/Count table shows without it
for w, r in (('tw', tw), ('lw', lw)):
    save('um_' + w, f'{U}?{r}', V)
    save('entry_' + w, f'{U}?{r}', V, ENTRY)
    save('ev_' + w, f'{U}/events?{r}', r'Events', CH)
    save('gd_' + w, f'{U}?{r}&{G}', V)
    save('gdentry_' + w, f'{U}?{r}&{G}', V, ENTRY)
    save('evgd_' + w, f'{U}/events?{r}&{G}', r'Events', CH)
    for e in ('guide-cta', 'guide-read', 'guide-related'):
        save(f'{e}_{w}', f'{U}?{r}&{ev(e)}', V)
    for e in ('tool-used', 'downloaded', 'file-added'):
        save(f'g{e}_{w}', f'{U}?{r}&{G}&{ev(e)}', V)
for e in ('tool-used', 'downloaded', 'file-added', 'error'):
    save(f'{e}_tw', f'{U}?{tw}&{ev(e)}', V)
for i in range(now.weekday() + 1):
    a = mon + dt.timedelta(days=i); b = min(a + dt.timedelta(days=1) - dt.timedelta(minutes=1), now)
    save('um_d' + a.strftime('%m%d'), f'{U}?{rg(a, b)}', V)
if 'gsc' in sys.argv[3:]:
    save('gsc', 'https://search.google.com/u/0/search-console/performance/search-analytics?resource_id=sc-domain%3Apdfslimio.com&num_of_days=7',
         r'(Total clicks|총 클릭수|클릭수)', n=16)
print('all saved', flush=True)
