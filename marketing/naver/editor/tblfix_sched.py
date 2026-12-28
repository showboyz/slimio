# tblfix_sched.py <win> <YYYY.MM.DD>... : restyle the tables of scheduled posts (see tblfix.py) and save them
# with their schedule unchanged. For each date: open the editor, skip the "작성 중인 글" prompt, pick the post
# from the 예약 발행 list, check its title against the draft, style every table, then open the 발행 panel and
# publish only if it still says 예약 · that date · 08:00 · 전체공개 and every table was styled. Otherwise it
# leaves the editor without saving. Drafts are matched by the 제목: line of marketing/naver/NN-*.html.
import glob, json, os, re, sys, time
import tblfix as tf
NAVER = os.path.dirname(tf.T)
EDITOR = 'https://blog.naver.com/todayz777?Redirect=Write&'

def log(*a): print(time.strftime('%H:%M:%S'), *a, flush=True)
def drafts():
    out = {}
    for f in sorted(glob.glob(f'{NAVER}/[0-9]*.html')):
        m = re.search(r'제목: (.*)', open(f).read())
        if m: out[m.group(1).strip()] = f
    return out
def go(url):
    tf.own_tab()   # the address bar belongs to the tab in front, which must be mine
    t = tf.tree(); i = tf.idx(t, r'^텍스트 필드 \(settable\) 주소창')
    j = None if i else tf.idx(t, r'^link 프롤로그$')
    if j:
        # 2026-12-10: Chrome's toolbar comes after the page in the tree, so on a long page (the blog home showing a
        # long newest post, where 발행 also lands) it falls past Orca's 1200-element limit. The blog's own 프롤로그
        # link leads to a short page in the same tab; then the address bar (and the tab strip) are back.
        tf.sh('orca', 'computer', 'click', '--app', 'com.google.Chrome', '--window-id', tf.W, '--element-index', j,
              '--no-screenshot'); time.sleep(5)
        tf.own_tab(); t = tf.tree(); i = tf.idx(t, r'^텍스트 필드 \(settable\) 주소창')
    if not i: raise SystemExit('no address bar in the tree (a find bar or dialog open?)')
    tf.sh('orca', 'computer', 'set-value', '--app', 'com.google.Chrome', '--window-id', tf.W, '--element-index', i, '--value', url)
    tf.k('click', '--element-index', i); tf.k('press-key', '--key', 'Return')
def leave_unsaved():
    # Chrome asks '사이트에서 나가시겠습니까?' in a window of its own since 2026-11-10 (leavedlg.sh); it is answered only
    # when it was not there before go(), so it can only be this window's
    pre = tf.leave_dialog()
    go('https://blog.naver.com/todayz777'); time.sleep(2)
    if not tf.press(r'^버튼 나가기$') and not pre: tf.leave_dialog(press=True)
    time.sleep(2)
def wait_for(pat, n=20):
    for _ in range(n):
        t = tf.tree()
        if re.search(pat, t): return t
        time.sleep(1)
def close_bubble():
    # after a Chrome restart its '이제 탭 그룹이 자동으로 저장됩니다.' bubble, a small window of its own, sits over the
    # 발행 button that finish.sh clicks by position (2026-11-15: the panel never opened and tag1.py found no tag box)
    ws = json.loads(tf.sh('orca', 'computer', 'list-windows', '--app', 'com.google.Chrome', '--json').stdout)['result']['windows']
    for w in ws:
        if '탭 그룹이 자동으로 저장' in w.get('title', ''):
            ow = tf.W; tf.W = str(w['id']); tf.press(r'^버튼 도움말 풍선 닫기$'); tf.W = ow

if __name__ == '__main__':
    tf.W = W = sys.argv[1]
    D = drafts()
    for date in sys.argv[2:]:
        if not tf.guard(): log(date, 'STOP owner busy for 3 h'); break
        go(EDITOR); time.sleep(5)
        t = wait_for(r'예약 발행 \d+ 건')
        if t and '작성 중인 글이 있습니다' in t: tf.press(r'^버튼 취소$'); time.sleep(1.5)
        tf.press(r'^버튼 예약 발행 \d+ 건'); time.sleep(1.5)
        t = tf.tree()
        item = [l for l in t.splitlines() if re.search(rf'\d+ 버튼 .* {re.escape(date)} 08:00$', l)]
        if len(item) != 1: log(date, 'FAIL list item', len(item)); continue
        title = re.match(rf'\s*\d+ 버튼 (.*) {re.escape(date)} 08:00$', item[0]).group(1).strip()
        draft = D.get(title)
        if not draft: log(date, 'FAIL no draft for', title); continue
        tf.press(rf'^버튼 .* {re.escape(date)} 08:00$'); time.sleep(4)
        if not wait_for(rf'텍스트, Value: {re.escape(title)}'): log(date, 'FAIL post did not load'); leave_unsaved(); continue
        log(date, os.path.basename(draft))
        try: n, ok = tf.fix(W, draft)
        except SystemExit as e: log(date, 'FAIL', e); leave_unsaved(); continue
        if n == 0: log(date, 'no tables, left as it was'); leave_unsaved(); continue
        if ok != n: log(date, f'FAIL styled {ok}/{n}, left without saving'); leave_unsaved(); continue
        if not tf.guard(): log(date, 'STOP owner busy for 3 h (post left open)'); break
        tf.press(r'^버튼 발행$'); time.sleep(2)
        t = tf.tree(); y, mo, d = date.split('.')
        tags = re.findall(r'\d+ (?:container|전환 버튼) (\S+?)(?:, Value: \d+)?\n', t.split('태그 편집')[1].split('발행 시간')[0]) if '태그 편집' in t else []
        ok_panel = (re.search(r'라디오 버튼 \(settable\) 예약, Value: 1', t) and f'Value: {y}. {mo}. {d}' in t
                    and re.search(r'시간 선택, Value: 08', t) and re.search(r'분 선택, Value: 00', t)
                    and re.search(r'전체공개, Value: 1', t) and len(tags) == 10)
        if not ok_panel: log(date, 'FAIL panel check, tags', len(tags)); leave_unsaved(); continue
        b = [l.split()[0] for l in t.splitlines() if re.match(r'\s*\d+ 버튼 발행$', l)]
        tf.sh('orca', 'computer', 'click', '--app', 'com.google.Chrome', '--window-id', W, '--element-index', b[-1], '--no-screenshot')
        tf.done(); time.sleep(5)
        home = re.search(r'주소창 및 검색창, Value: blog\.naver\.com/todayz777(,|$)', tf.tree(), re.M)
        log(date, f'SAVED {ok}/{n} tables' if home else 'CHECK: publish clicked but did not return to the blog home')
