# sessions.py <win> <outdir> <first-day YYYY-MM-DD> <last-day YYYY-MM-DD> [event] : read only. For each KST day, opens
# Umami's Sessions list filtered to that day and to one event (default tool-used) and saves every page's tree to
# <outdir>/<day>_p<n>.txt. With the event filter Umami counts only that event per session (the 'events' column; the
# filter reads the raw event table, umami src/queries/sql/sessions/getWebsiteSessions.ts), so with tool-used the
# column is how many tool uses that visitor made that day (SlimIO.consume() fires tool-used once per counted use).
# Pages hold 20 sessions (?page=N); the page's 'N records' / 'Page x of y' drive the paging and the row check. Parse the saved trees with sessions_count.py. Run: WK=sessions.py bash wk_away.sh
# <outdir> 2026-11-01 2026-12-09 [event] [days-per-bucket, e.g. tool-used 7 for weeks; a Umami session is one
# browser+IP for a calendar month, so a week across two months splits a visitor in two]. Written 2026-12-10 for the owner's question about daily heavy users (HANDOFF 2-113).
import sys, os, time, re, json, datetime as dt
sys.path.insert(0, '/Users/home/orca/projects/slimio/marketing/naver/editor')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tblfix as tf
from tblfix_sched import go
from sessions_count import row_tuples
tf.W = sys.argv[1]; out = sys.argv[2]; os.makedirs(out, exist_ok=True)
first, last = (dt.date.fromisoformat(x) for x in sys.argv[3:5])
event = sys.argv[5] if len(sys.argv) > 5 else 'tool-used'
step = int(sys.argv[6]) if len(sys.argv) > 6 else 1   # days per bucket: 7 counts each visitor's uses over a week
U = 'https://cloud.umami.is/analytics/us/websites/ab53f00a-b92a-4d4d-aaf0-6b5329869de7/sessions'
K = dt.timezone(dt.timedelta(hours=9))
ms = lambda d: int(dt.datetime(d.year, d.month, d.day, tzinfo=K).timestamp() * 1000)

def table_text(t=None):
    # the Sessions table draws only the rows in view (12 of a page's 20 in my window, 12/10); read the table element
    # itself, and keep the 'N records' / 'Page x of y' lines that sit under it
    t = t or tf.tree()
    m = re.search(r'^\s*(\d+) 표\s*$', t, re.M)
    foot = '\n'.join(l for l in t.splitlines() if re.search(r'\d+ records|Page \d+ of \d+', l))
    if not m: return t, None
    r = tf.sh('orca', 'computer', 'get-app-state', '--app', 'com.google.Chrome', '--window-id', tf.W, '--json',
              '--no-screenshot', '--element-index', m.group(1))
    try: return json.loads(r.stdout)['result']['snapshot']['treeText'] + '\n' + foot, m.group(1)
    except Exception: return t, m.group(1)

def page_rows(n):
    # top view, then scroll the table to its end and take the bottom view; join them where they overlap (the overlap
    # must match row for row, or the page is reported as not joined)
    t, i = table_text(); top = row_tuples(t); raw = [t]
    if len(top) >= n or not i: return top, raw, 'top'
    tf.sh('orca', 'computer', 'scroll', '--app', 'com.google.Chrome', '--window-id', tf.W, '--element-index', i,
          '--direction', 'down', '--pages', '10', '--no-screenshot'); tf.done(); time.sleep(2)
    b, _ = table_text(); bot = row_tuples(b); raw.append(b)
    k = len(top) + len(bot) - n
    if 0 <= k <= len(bot) and top[len(top) - k:] == bot[:k]: return top + bot[k:], raw, 'joined'
    return top, raw, f'NOT JOINED top={len(top)} bottom={len(bot)} n={n}'

def load(url):
    if not tf.guard(): print('STOP owner busy', flush=True); sys.exit(2)
    go(url); tf.done(); t = ''
    for _ in range(25):
        time.sleep(1.5); t = tf.tree()
        if 'Loading' not in t and (re.search(r'Last seen', t) or re.search(r'No data|데이터가 없', t)): break
    time.sleep(2)
    return tf.tree()

d = first
while d <= last:
    rng = f'date=range:{ms(d)}:{ms(d + dt.timedelta(days=step)) - 1}'
    got, records, pages, notes = [], None, 1, []
    p = 1
    while p <= pages:
        t = load(f'{U}?{rng}&event=eq.{event}' + (f'&page={p}' if p > 1 else ''))
        m = re.search(r'(\d+) records', t); records = int(m.group(1)) if m else records
        m = re.search(r'Page \d+ of (\d+)', t); pages = int(m.group(1)) if m else pages
        n = min(20, records - 20 * (p - 1)) if records is not None else 20
        r, raw, how = page_rows(n)
        for j, x in enumerate(raw): open(f'{out}/{d}_p{p}{"ab"[j]}.txt', 'w').write(x)
        if 'Last seen' in t and not r:
            print(f'{d} PARSE? the table is there but no rows were read — check {out}/{d}_p{p}a.txt', flush=True); sys.exit(3)
        if how.startswith('NOT'): notes.append(f'p{p} {how}')
        got += [int(x[2]) for x in r]; p += 1
    json.dump({'day': str(d), 'records': records, 'events': got, 'notes': notes}, open(f'{out}/{d}.json', 'w'))
    ok = 'OK' if records is None or len(got) == records else f'MISSING {records - len(got)}'
    print(f'{d} sessions={len(got)} records={records} pages={pages} 10+={sum(x >= 10 for x in got)} max={max(got, default=0)} {ok} {" ".join(notes)}', flush=True)
    d += dt.timedelta(days=step)
