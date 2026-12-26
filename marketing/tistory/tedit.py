# tedit.py <win> <draft.html> <post-id> (<YYYY-MM-DD> <HH> | live) [panel] : put the draft's body into an existing Tistory
# post. For a reserved post give its date and hour: the panel must still say 공개 · 예약 · that date · HH:00 (it sets
# them again if not) and the post list must show the [예약] row. For a published post give 'live': its date is left
# alone and the public page must show the buttons afterwards. Opens /manage/newpost/<id>, checks the title is the
# draft's, HTML mode, select-all + paste the body, 완료, panel checks, 공개 발행. 'panel' stops with the panel open and
# prints it (to look at a case the script doesn't know yet). Stops on the first thing that doesn't look right.
import os, sys, re, time, subprocess, urllib.request, html, json
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '../naver/editor'))
import tblfix as tf
from tblfix_sched import go, wait_for
W, draft, pid = sys.argv[1], sys.argv[2], sys.argv[3]
LIVE = sys.argv[4] == 'live'
date, hh = (None, None) if LIVE else (sys.argv[4], int(sys.argv[5]))
STOP_AT_PANEL = sys.argv[-1] == 'panel'
tf.W = W
src = open(draft).read()
title = re.search(r'제목: (.*)', src).group(1).strip()
body = re.sub(r'^<!--.*?-->\s*', '', src, flags=re.S).strip() + '\n'
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import cta
if body.count(cta.EYEBROW) != 1 or cta.EYEBROW_END in body:   # marketing/WRITING.md: one button per post
    sys.exit(f'{draft}: not exactly one SlimIO button box - run python3 marketing/tistory/cta.py {draft} first')

def need(ok, why):
    if not ok: print('FAIL', why, flush=True); sys.exit(1)
def log(*a): print(time.strftime('%H:%M:%S'), *a, flush=True)

def leave_prompt():
    # the editor asks Chrome's 'leave site?' when we navigate away; nothing of ours is saved half-way, so leave.
    # A stopped run can also leave Chrome's find bar or a menu open over the page.
    for _ in range(4):
        t = tf.tree()
        if '사이트에서 나가시겠습니까' in t: tf.press(r'^버튼 나가기$'); time.sleep(3)
        elif tf.idx(t, r'^버튼 검색 바 닫기$'): tf.press(r'^버튼 검색 바 닫기$'); time.sleep(0.5)
        elif not re.search(r'^0 표준 윈도우', t, re.M): tf.sh('bash', f'{tf.T}/k.sh', W, 'press-key', '--key', 'Escape'); tf.done(); time.sleep(0.5)
        else: return
leave_prompt()
go(f'https://ddoua.tistory.com/manage/newpost/{pid}?type=post'); tf.done(); time.sleep(2)
leave_prompt(); time.sleep(2)
t = wait_for(r'제목을 입력하세요|작성 중인 글|이어서 작성', 30) or ''
if '작성 중인 글' in t or '이어서 작성' in t:   # resume-draft prompt: keep the saved post, not a stale draft
    tf.press(r'^버튼 취소$'); time.sleep(1.5); t = tf.tree()
got = next((l for l in t.splitlines() if '제목을 입력하세요' in l), '')
# the title shows as '…, Value: X' in older Orca trees and as '… (settable) X' since 12/2026 (12/26: T44 stopped here)
need(f'Value: {title}' in got or f'(settable) {title}' in got, f'title field {got.strip()[:90]!r} is not the draft title')
MODE = r'^(팝업 )?버튼 {}( 더보기)?$'   # new post: '팝업 버튼 기본모드'; edit page: '버튼 HTML 더보기'
if tf.idx(t, MODE.format('기본모드')):
    # as in tnew.py: since the 11/25 Orca update a background press of 기본모드 may not open its menu (12/26: T44 stopped
    # at 'HTML item'), so a foreground click follows; these scripts run only while the owner is away (guard.sh)
    HTMLITEM = r'^(메뉴 항목|텍스트|버튼|항목)( \(selected\))? HTML$'
    for n in range(3):
        i = tf.idx(tf.tree(), MODE.format('기본모드')); need(i, 'mode menu')
        if n == 0: tf.press(MODE.format('기본모드'))
        else: tf.k('click', '--element-index', i, '--restore-window')
        time.sleep(1.5)
        if tf.idx(tf.tree(), HTMLITEM): break
    need(tf.press(HTMLITEM), 'HTML item'); time.sleep(1.2)
    tf.press(r'^버튼 확인$'); time.sleep(1.5)
need(tf.idx(tf.tree(), MODE.format('HTML')), 'not in HTML mode')
i = tf.idx(tf.tree(), r'^텍스트 엔트리 영역 \(settable\)$'); need(i, 'body field')
tf.k('click', '--element-index', i); time.sleep(0.4)
# Paste only once the whole old body is selected, checked by copying the selection: it must hold the body's first and
# last paragraphs (unchanged between versions) and most of its length. 2026-10-31: a paste without a working
# select-all went in front of the old body and both were saved. Since 12/2026 background input doesn't reach the
# editor (12/26: right-click 'background_unavailable'), so these keys and clicks go to the front window
# (--restore-window); tedit.py runs only while the owner is away (guard.sh).
marks = [tf.plain(p)[:20] for p in re.findall(r'<p[^>]*>(.*?)</p>', body, re.S) if len(tf.plain(p)) > 25]
marks = [marks[0], marks[-1]]
def selected_all():
    subprocess.run('pbcopy', input='', text=True); time.sleep(0.2)
    tf.k('hotkey', '--key', 'CmdOrCtrl+C', '--restore-window'); time.sleep(0.8)
    got = subprocess.run('pbpaste', capture_output=True, text=True).stdout
    open(os.path.join(os.environ.get('TMPDIR', '/tmp'), f'tedit_sel_{pid}.txt'), 'w').write(got)   # to look at after a stop
    plain = html.unescape(got)   # Tistory keeps '·' as &middot; and '"' as &quot; (12/26: both marks missed)
    ok = len(got) > 0.6 * len(body) and all(m in plain for m in marks)
    log('selection', len(got), 'chars', 'ok' if ok else 'not the whole body')
    return ok
X, Y = 1000, 420
tf.k('hotkey', '--key', 'CmdOrCtrl+A', '--restore-window'); time.sleep(0.5)
if not selected_all():   # Chrome's context menu 모두 선택: right-click inside the code, the menu opens down-right of the pointer
    tf.k('click', '--element-index', i, '--restore-window'); time.sleep(0.4)
    tf.k('click', '--x', str(X), '--y', str(Y), '--mouse-button', 'right', '--restore-window'); time.sleep(1)
    tf.k('click', '--x', str(X + 38), '--y', str(Y + 206), '--restore-window'); time.sleep(0.6)
    need(selected_all(), 'select-all (nothing pasted)')
subprocess.run('pbcopy', input=body, text=True); time.sleep(0.2)
tf.k('hotkey', '--key', 'CmdOrCtrl+V', '--restore-window'); time.sleep(2)
log('body replaced', len(body), 'chars')

def win_size():   # as in tnew.py
    r = tf.sh('orca', 'computer', 'list-windows', '--app', 'com.google.Chrome', '--json')
    try: w = next(x for x in json.loads(r.stdout)['result']['windows'] if str(x['id']) == str(W)); return w['width'], w['height']
    except Exception: return 1875, 1200
def open_panel():
    # as in tnew.py (12/10): press the 완료 element first, then click its spot from the window's bottom-right corner
    # (the old fixed spot 1772,1166 was for a 1875×1200 window; 12/26 T44 stopped here). Front window: owner away only.
    for n in range(4):
        if tf.idx(tf.tree(), r'^라디오 버튼 \(settable\) 공개,'): return True
        if n < 2: tf.press(r'^버튼 완료$'); time.sleep(2.5); continue
        ww, wh = win_size()
        tf.sh('bash', f'{tf.T}/k.sh', W, 'click', '--x', str(ww - 103), '--y', str(wh - 34), '--restore-window'); tf.done(); time.sleep(2.5)
    return bool(tf.idx(tf.tree(), r'^라디오 버튼 \(settable\) 공개,'))
if not open_panel():
    open(os.path.join(os.environ.get('TMPDIR', '/tmp'), 'tedit_fail.txt'), 'w').write(tf.tree())
    need(False, 'publish panel')
if STOP_AT_PANEL:
    t = tf.tree(); a = t.find('발행정보 입력폼')
    print(t[a:a + 3000]); sys.exit(0)
need(tf.press(r'^라디오 버튼 \(settable\) 공개, Value: 0$') or tf.idx(tf.tree(), r'^라디오 버튼 \(settable\) 공개, Value: 1$'), 'public radio')
time.sleep(0.8)
def val(name):
    l = [x for x in tf.tree().splitlines() if f'증감자 {name}' in x]
    return (int(re.search(r'Value: (\d+)', l[0]).group(1)), l[0].split()[0]) if l else (None, None)
if not LIVE:
    y, mo, d = (int(x) for x in date.split('-'))
    if not (tf.idx(tf.tree(), rf'^버튼 {date}$') and val('시간')[0] == hh and val('분')[0] == 0):
        log('reservation not shown as', date, hh, '- setting it again')
        need(tf.press(r'^버튼 예약$'), 'reserve button'); time.sleep(1)
        need(tf.press(r'^버튼 20\d\d-\d\d-\d\d$'), 'date button'); time.sleep(1)
        for _ in range(3):
            if f'{y}년 {mo}월' in tf.tree(): break
            tf.press(r'^버튼 다음날짜$'); time.sleep(0.8)
        need(f'{y}년 {mo}월' in tf.tree(), 'month')
        need(tf.press(rf'^버튼 {d}$'), 'day'); time.sleep(0.8)
        def step(name, target):
            for _ in range(70):
                v, i = val(name)
                if v == target: return True
                tf.sh('orca', 'computer', 'perform-secondary-action', '--app', 'com.google.Chrome', '--window-id', W, '--element-index', i,
                      '--action', 'increment' if v < target else 'decrement', '--no-screenshot'); time.sleep(0.15)
            return False
        need(step('시간', hh) and step('분', 0), 'time')
    need(tf.idx(tf.tree(), rf'^버튼 {date}$') and val('시간')[0] == hh and val('분')[0] == 0, 'reservation in the panel')
else:
    need(not tf.idx(tf.tree(), r'^증감자 시간'), 'a published post shows a reservation time')
b = tf.idx(tf.tree(), r'^버튼 (공개 발행|공개 수정|수정|발행)$'); need(b, 'publish button')
tf.k('click', '--element-index', b, '--restore-window')   # a background click may not land (12/26); fails loudly if not
tf.done(); time.sleep(6)
def snippets():
    text = re.sub(r'<div style="margin:36px auto.*?</div>', '', body, flags=re.S)   # not the boxes' own lines
    paras = [tf.plain(p) for p in re.findall(r'<p[^>]*>(.*?)</p>', text, re.S)]
    paras = [p for p in paras if len(p) > 25]
    return [paras[0][:20], paras[-1][:20], cta.EYEBROW]
def check_saved():
    leave_prompt()
    go(f'https://ddoua.tistory.com/manage/newpost/{pid}?type=post'); tf.done(); time.sleep(2)
    leave_prompt(); wait_for(r'제목을 입력하세요', 30); time.sleep(2)
    l = next((l for l in tf.tree().splitlines() if '글 내용 입력' in l), '')
    if not l: return 'reopened in HTML mode, counts not checked'
    n = {s: l.count(s) for s in snippets()}
    n[cta.EYEBROW_END] = l.count(cta.EYEBROW_END) + 1   # must be gone (0 + 1 == 1)
    need(all(v == 1 for v in n.values()), f'saved body is not the draft once: {n}')
    return 'saved body checked once each'
if LIVE:
    time.sleep(4)
    page = urllib.request.urlopen(urllib.request.Request(f'https://ddoua.tistory.com/{pid}?t={int(time.time())}',
                                                         headers={'User-Agent': 'Mozilla/5.0'})).read().decode()
    art = re.search(r'contents_style">(.*?)<!-- System - START -->', page, re.S)   # the article, not the meta tags
    art = art.group(1) if art else ''
    need(len(re.findall(r'margin:\s*36px auto', art)) == 1 and cta.EYEBROW_END not in art, 'the public page does not show exactly one button')
    text = ' '.join(tf.plain(art).split())
    need(all(text.count(' '.join(s.split())) == 1 for s in snippets()), 'the public page has the body more than once')
    log('SAVED live', title[:30], f'https://ddoua.tistory.com/{pid}', check_saved())
else:
    rows = tf.tree().splitlines()
    k = [n for n, l in enumerate(rows) if '[예약]' in l and title[:25] in l]
    need(k, 'no [예약] row')
    when = next((l for l in rows[k[0]:k[0] + 12] if re.search(r'20\d\d-\d\d-\d\d \d\d:\d\d', l)), '')
    log('SAVED', title[:30], re.search(r'20\d\d-\S+ \S+', when).group(0) if when else '?', check_saved())
