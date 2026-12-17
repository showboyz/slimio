# rank_pg.py <win> <outdir> <tag> <y> <x for page 2> <x for page 3> … : read only. The blog's 조회수 순위 shows 20 posts a
# page (up to 300). Its pager is one container in the window tree with no page elements inside, so pages are clicked by
# window coordinates: scroll to the bottom (3 pages down), click the number, save the tree there (rows ~7-20) and again
# after scrolling back up (rows 1-~18); merge by title. Page 1 must be saved before (the tree at the top has rows 1-20).
# Coordinates come from a screenshot of the scrolled-down page: on 12/17 (window 1710 wide) y was 689-691 and
# x 795/821/846/873/899 with 6 pages, 808/834/859/885 with 5 (the pager is centred). Written 2026-12-17 (HANDOFF 2-117).
import sys, time, re, json
sys.path.insert(0, '/Users/home/orca/projects/slimio/marketing/naver/editor')
import tblfix as tf
tf.W, out, tag, y = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]; xs = sys.argv[5:]
def first(t):
    m = re.search(r'행 (\d+) .* \d[\d,]* 글 2026', t); return m.group(1) if m else None
def per(t):
    m = re.search(r'텍스트 (2026\.[0-9.]+(?: ~ 2026\.[0-9.]+)?)\n', t); return m.group(1) if m else '?'
if not tf.guard(): sys.exit('busy')
t = tf.tree(); open(f'{out}/{tag}_p1.txt', 'w').write(t); print(tag, per(t), 'p1', first(t), flush=True)
for n, x in enumerate(xs, 2):
    if not tf.guard(): sys.exit('busy')
    tf.sh('orca', 'computer', 'scroll', '--app', 'com.google.Chrome', '--window-id', tf.W, '--x', '600', '--y', '600', '--direction', 'down', '--pages', '3', '--no-screenshot')
    time.sleep(1.5)
    tf.sh('orca', 'computer', 'click', '--app', 'com.google.Chrome', '--window-id', tf.W, '--x', x, '--y', y, '--no-screenshot')
    tf.done(); want = str((n - 1) * 20 + 1)
    for _ in range(12):
        time.sleep(1.5); t = tf.tree()
        if first(t) and int(first(t)) >= int(want) - 2: break
    open(f'{out}/{tag}_p{n}.txt', 'w').write(t)
    tf.sh('orca', 'computer', 'scroll', '--app', 'com.google.Chrome', '--window-id', tf.W, '--x', '600', '--y', '600', '--direction', 'up', '--pages', '3', '--no-screenshot')
    time.sleep(2); t2 = tf.tree(); open(f'{out}/{tag}_p{n}top.txt', 'w').write(t2)
    print(tag, per(t), f'p{n}', first(t), 'top', first(t2), flush=True)
tf.done()
