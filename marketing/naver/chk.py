# chk.py <url> <phrase>... : fetch the page (charset from header/meta, euc-kr fallback), strip tags, report each phrase
# found (OK) or not (MISS), ignoring spaces. For checking that a draft's key sentences match the official source.
# (Was scratchpad r1128/blog2/chk.py; moved here 12/6 after the scratchpad was cleared.)
import sys, re, html, urllib.request
u = sys.argv[1]
raw = urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'Mozilla/5.0', 'Accept-Language': 'ko'}), timeout=30).read()
m = re.search(rb'charset=["\']?([\w-]+)', raw[:3000])
cs = (m.group(1).decode() if m else 'utf-8')
try: t = raw.decode(cs)
except Exception: t = raw.decode('euc-kr', 'replace')
t = html.unescape(re.sub(r'<[^>]+>', ' ', re.sub(r'(?s)<(script|style).*?</\1>', ' ', t)))
t = re.sub(r'\s+', ' ', t)
norm = lambda s: re.sub(r'\s+', '', s)
nt = norm(t)
for p in sys.argv[2:]:
    i = nt.find(norm(p))
    print('OK  ' if i >= 0 else 'MISS', p[:70])
