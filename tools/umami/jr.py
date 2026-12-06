# jr.py <win> <outdir> <steps> <start-step>… : Umami Journeys for this week (Mon 00:00 KST → now), read only. For each
# start step (a path like /ko/guides/x.html or an event name like guide-cta) sets Steps and Start Step on the page and
# saves the tree to <outdir>/jr_<n>.txt; each step there is 'container, Text: N visitors' + 'container, Text: <item> <count> …'.
# Start Step takes set-value; Steps is clicked open and its option clicked. A start step must be a session's FIRST step
# (an event like guide-cta matched only 3 sessions), so start from a page path. Run: WK=jr.py bash wk_away.sh <outdir> 5 /ko/guides/x.html …
import sys, os, time, re, datetime as dt
sys.path.insert(0, '/Users/home/orca/projects/slimio/marketing/naver/editor')
import tblfix as tf
from tblfix_sched import go
tf.W = sys.argv[1]; out = sys.argv[2]; steps = sys.argv[3]; starts = sys.argv[4:]; os.makedirs(out, exist_ok=True)
U = 'https://cloud.umami.is/analytics/us/websites/ab53f00a-b92a-4d4d-aaf0-6b5329869de7'
K = dt.timezone(dt.timedelta(hours=9)); now = dt.datetime.now(K)
mon = now.replace(hour=0, minute=0, second=0, microsecond=0) - dt.timedelta(days=now.weekday())
ms = lambda d: int(d.timestamp() * 1000)
oc = lambda *a: tf.sh('orca', 'computer', *a, '--app', 'com.google.Chrome', '--window-id', tf.W, '--no-screenshot')

def pick(combo_pat, value, typed=True):
    # Start Step takes typed text (set-value alone sets it, 12/6). Steps does not: click the combo to open its list,
    # then click the option named value among the lines that were not in the tree before the click.
    t0 = tf.tree(); i = tf.idx(t0, combo_pat)
    if not i: return f'no combo {combo_pat}'
    if typed:
        oc('set-value', '--element-index', i, '--value', value); tf.done(); time.sleep(1.5)
        return 'set' if re.search(re.escape(value), tf.tree()) else 'not set'
    oc('click', '--element-index', i); tf.done(); time.sleep(1.5)
    t = tf.tree(); old = set(re.sub(r'^\s*\d+ ', '', l) for l in t0.splitlines())
    for l in t.splitlines():
        m = re.match(r'\s*(\d+) (.*)', l)
        if m and m.group(2) not in old and re.search(rf'(^| ){re.escape(value)}(, Value: \d)?$', m.group(2)):
            oc('click', '--element-index', m.group(1)); tf.done(); time.sleep(3)
            v = re.search(combo_pat + r'[^\n]*Value: (\S+)', tf.tree())
            return 'ok' if v and v.group(1) == value else f'clicked {m.group(2)!r}, value now {v.group(1) if v else "?"}'
    open(os.path.join(out, 'jr_opts.txt'), 'w').write(t)
    return 'no option (tree in jr_opts.txt)'

for n, s in enumerate(starts):
    if not tf.guard(): print('STOP owner busy', flush=True); sys.exit(2)
    go(f'{U}/journeys?date=range:{ms(mon)}:{ms(now)}'); tf.done()
    for _ in range(20):
        time.sleep(1.5)
        if re.search(r'Text: \d+ visitors', tf.tree()): break
    print(n, s, 'steps', pick(r'^콤보 상자 \(settable\) Steps', steps, typed=False), flush=True)
    print(n, s, 'start', pick(r'^콤보 상자 \(settable\) Start Step', s), flush=True)
    t = ''
    for _ in range(15):
        time.sleep(2); t = tf.tree()
        if re.search(r'Start Step, Value: ' + re.escape(s), t) and re.search(r'Text: \d+ visitors', t): break
    time.sleep(3); t = tf.tree(); open(os.path.join(out, f'jr_{n}.txt'), 'w').write(t)
    for m in re.finditer(r'container, Text: (\d+ visitors)\n\s*\d+ container, Text: ([^\n]*)', t):
        print('   ', m.group(1), '|', m.group(2)[:300], flush=True)
print('all saved', flush=True)
