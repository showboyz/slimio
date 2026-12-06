# props.py <win> <outdir> <event> <property> [<event> <property>…] : Umami events → Properties tab for this week
# (Mon 00:00 KST → now) and last week to the same time; for each pair picks the event and the property and saves the
# tree to <outdir>/prop_<event>_<property>_<tw|lw>.txt, printing its value/count table. Read only.
# The tab's Event box is a combo (click it, then the option); Property opens from the 'Open' popup button after the
# 'Property' label (agg.py of 11/6). On any miss the tree is saved as <outdir>/props_fail.txt.
# Run: WK=props.py bash wk_away.sh <outdir> error kind error msg      HANDOFF 2-109.
import sys, os, time, re, datetime as dt
sys.path.insert(0, '/Users/home/orca/projects/slimio/marketing/naver/editor')
import tblfix as tf
from tblfix_sched import go
tf.W = sys.argv[1]; out = sys.argv[2]; pairs = list(zip(sys.argv[3::2], sys.argv[4::2])); os.makedirs(out, exist_ok=True)
U = 'https://cloud.umami.is/analytics/us/websites/ab53f00a-b92a-4d4d-aaf0-6b5329869de7'
K = dt.timezone(dt.timedelta(hours=9)); now = dt.datetime.now(K)
mon = now.replace(hour=0, minute=0, second=0, microsecond=0) - dt.timedelta(days=now.weekday())
ms = lambda d: int(d.timestamp() * 1000)
rg = lambda a, b: f'date=range:{ms(a)}:{ms(b)}'
W7 = dt.timedelta(days=7)
oc = lambda *a: tf.sh('orca', 'computer', *a, '--app', 'com.google.Chrome', '--window-id', tf.W, '--no-screenshot')
lines = lambda t: [m for m in (re.match(r'\s*(\d+) (.*)$', l) for l in t.splitlines()) if m]
text = lambda s: re.sub(r'^(텍스트|static text),? (Value: )?', '', s)

def fail(msg):
    open(os.path.join(out, 'props_fail.txt'), 'w').write(tf.tree()); print('FAIL', msg, flush=True); tf.done(); sys.exit(1)

def after(t, label, pat):   # first element matching pat after the static text equal to label
    seen = False
    for m in lines(t):
        if text(m.group(2)) == label and m.group(2).startswith('텍스트'): seen = True; continue
        if seen and re.search(pat, m.group(2)): return m.group(1)

def option(t0, name):       # a line equal to name that was not in the tree t0 (a newly opened list)
    old = {m.group(2) for m in lines(t0)}
    for m in lines(tf.tree()):
        if m.group(2) not in old and (text(m.group(2)) == name or re.search(rf' {re.escape(name)}$', m.group(2))): return m.group(1)
    for m in lines(tf.tree()):   # list already in the tree
        if text(m.group(2)) == name and not m.group(2).startswith('텍스트 필드'): return m.group(1)

def table(t):
    v = [text(m.group(2)) for m in lines(t) if m.group(2).startswith('텍스트')]
    k = next((i for i in range(len(v)) if v[i] == 'Count'), None)
    if k is None: return 'no table'
    rows = []; j = k + 1
    while j + 1 < len(v) and re.fullmatch(r'[\d.]+k?', v[j + 1]):
        rows.append(f'{v[j]} = {v[j + 1]}'); j += 2
        if j < len(v) and re.fullmatch(r'\d+%', v[j]): j += 1
    return '\n    '.join(rows) or 'empty'

for w, r in (('tw', rg(mon, now)), ('lw', rg(mon - W7, now - W7))):
    for ev, prop in pairs:
        if not tf.guard(): print('STOP owner busy', flush=True); sys.exit(2)
        go(f'{U}/events?{r}'); tf.done()
        for _ in range(20):
            time.sleep(1.5)
            if re.search(r'Text: Visitors \S+', tf.tree()): break
        time.sleep(2)
        if not tf.press(r'^tab[^\n]* Properties'): fail('no Properties tab')
        time.sleep(3); t = tf.tree()
        i = after(t, 'Event', r'^(콤보 상자|팝업 버튼)')
        if not i: fail('no Event box')
        oc('click', '--element-index', i); tf.done(); time.sleep(1.5)
        o = option(t, ev)
        if not o: fail(f'no option {ev}')
        oc('click', '--element-index', o); tf.done(); time.sleep(4); t = tf.tree()
        i = after(t, 'Property', r'^(팝업 버튼|콤보 상자)')
        if not i: fail('no Property box')
        oc('click', '--element-index', i); tf.done(); time.sleep(1.5)
        o = option(t, prop)
        if not o: fail(f'no option {prop}')
        oc('click', '--element-index', o); tf.done(); time.sleep(5); t = tf.tree()
        open(os.path.join(out, f'prop_{ev}_{prop}_{w}.txt'), 'w').write(t)
        print(f'{w} {ev}/{prop}:\n    ' + table(t), flush=True)
print('all saved', flush=True)
