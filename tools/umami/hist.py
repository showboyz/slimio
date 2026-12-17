# hist.py <win> <outdir> : read only. Numbers since the start, for the owner's "지금까지 분석" (2026-12-17, HANDOFF 2-117).
# Saves each page's tree to <outdir>/<name>.txt:
#   blog stats (admin.blog.naver.com/todayz777/stat): views by week (two pages back) and by month, unique visitors by
#   week, the monthly post ranking for Dec, Nov and Oct, the monthly 유입분석 for Dec and Nov;
#   AdPost: the income report (its default week, then 월간);
#   Umami: one overview per 7-day span from Tue 9/29 (Tue-Mon, not Mon-Sun), one per month, the whole span and its events
#   page (full tables: um_more.py);
#   GSC performance for 3 months and 28 days (todays777 is /u/0/).
# Never presses anything but the period menus, 이전 기간 조회, 애드포스트 시작하기, the report's 더보기 and 월간.
# Notes from the 12/17 run: the blog's 월간 ranking opens on the last full month (Nov), the AdPost 월간 button did not
# change the report (it shows the last 7 days), and the ranking shows 20 posts a page (rank_pg.py reads the rest).
# Run: WK=hist.py bash wk_away.sh <outdir>
import sys, os, time, re, datetime as dt
sys.path.insert(0, '/Users/home/orca/projects/slimio/marketing/naver/editor')
import tblfix as tf
from tblfix_sched import go
tf.W = sys.argv[1]; out = sys.argv[2]; os.makedirs(out, exist_ok=True)

def wait(pat, n=20):
    t = ''
    for _ in range(n):
        time.sleep(1.5); t = tf.tree()
        if re.search(pat, t) and 'Loading' not in t: return t
    return t
def keep(name, pat):
    time.sleep(3); t = tf.tree(); open(os.path.join(out, name + '.txt'), 'w').write(t)
    print(name, 'saved', len(t.splitlines()), 'lines' if re.search(pat, t) else 'PATTERN MISSING', flush=True)
def check():
    if not tf.guard(): print('STOP owner busy', flush=True); sys.exit(2)
def page(name, url, pat, n=20):
    check(); go(url); tf.done(); wait(pat, n); keep(name, pat)
def press(name, rx, pat):
    check(); ok = tf.press(rx); tf.done()
    if not ok: print(name, 'no', rx, flush=True)
    time.sleep(5); wait(pat); keep(name, pat)

# --- blog stats
B = 'https://admin.blog.naver.com/todayz777/stat/'
ROW = r'행 2026\.'
WK, MO, PREV = r'^메뉴 항목 주간', r'^메뉴 항목 월간', r'^link 이전 기간 조회'
page('b_pv_day', B + 'visit_pv', ROW)
press('b_pv_week', WK, ROW)
press('b_pv_week_prev', PREV, ROW)
press('b_pv_month', MO, ROW)
page('b_uv_day', B + 'uv', ROW)
press('b_uv_week', WK, ROW)
RK = r'행 1 '
page('b_rank_day', B + 'rank_pv', RK)
press('b_rank_m12', MO, RK)
press('b_rank_m11', PREV, RK)
press('b_rank_m10', PREV, RK)
page('b_ref_day', B + 'referer', r'유입')
press('b_ref_m12', MO, r'유입')
press('b_ref_m11', PREV, r'유입')

# --- AdPost income report
check(); go('https://adpost.naver.com/'); tf.done(); t = wait(r'수입 현황|애드포스트 시작하기')
if '수입 현황' not in t:
    tf.press(r'애드포스트 시작하기'); tf.done(); wait(r'수입 현황')
press('ad_rep_week', r'^link 더보기$', r'행 2026\.')
press('ad_rep_month', r'^버튼 월간$', r'2026\.1[0-2]')

# --- Umami
U = 'https://cloud.umami.is/analytics/us/websites/ab53f00a-b92a-4d4d-aaf0-6b5329869de7'
K = dt.timezone(dt.timedelta(hours=9)); now = dt.datetime.now(K)
ms = lambda d: int(d.timestamp() * 1000)
rg = lambda a, b: f'date=range:{ms(a)}:{ms(min(b, now))}'
V = r'Text: Visitors \S+'
d0 = dt.datetime(2026, 9, 29, tzinfo=K)
a = d0
while a < now:
    b = a + dt.timedelta(days=7) - dt.timedelta(seconds=1)
    page('um_w' + a.strftime('%m%d'), f'{U}?{rg(a, b)}', V)
    a += dt.timedelta(days=7)
for m in (10, 11, 12):
    a = dt.datetime(2026, m, 1, tzinfo=K); b = (dt.datetime(2026 + m // 12, m % 12 + 1, 1, tzinfo=K)) - dt.timedelta(seconds=1)
    page(f'um_m{m}', f'{U}?{rg(a, b)}', V)
whole = rg(dt.datetime(2026, 10, 1, tzinfo=K), now)
page('um_all', f'{U}?{whole}', V)
page('um_all_ev', f'{U}/events?{whole}', r'Events')

# --- GSC performance
G = 'https://search.google.com/u/0/search-console/performance/search-analytics?resource_id=sc-domain%3Apdfslimio.com&num_of_days='
page('gsc90', G + '90', r'(Total clicks|총 클릭수|클릭수)', 16)
page('gsc28', G + '28', r'(Total clicks|총 클릭수|클릭수)', 16)
print('all saved', flush=True)
