# nav.py <win> <url> : point my own window at a URL through its address bar. Uses tblfix_sched.go(), which also
# handles a page too long for the tree to reach the address bar (2026-12-10: Chrome's toolbar now comes after the page
# in the tree; on the blog home it fell past Orca's 1200-element limit, so it clicks the blog's 프롤로그 link first).
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tblfix as tf
from tblfix_sched import go
tf.W = sys.argv[1]
go(sys.argv[2]); print(True)
