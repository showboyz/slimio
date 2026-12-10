# sessions_count.py <dir> : read the per-day <day>.json files written by sessions.py and print, for each day, how many visitors used a tool
# and how many of them reached 5, 10 and 20 uses that day (20 is the daily free limit per browser), then the totals.
# rows(tree) is also imported by sessions.py: the 'events' number of each row of Umami's Sessions table.
import sys, re, glob, os, collections

def vals(t):
    # Orca prints static text as '<n> 텍스트 X' (since 1.4.274) or ', Value: X'; read both, in tree order
    return re.findall(r'(?:Value: |^\s*\d+ 텍스트 )(.*)$', t, re.M)

def row_tuples(t):
    # one tuple per table row (the line '<n> 행 Avatar…' starts a row): every text in it, in order. visits, views and
    # events are the first three; the rest (location, browser, OS, device, last seen) tell two rows apart when the two
    # views of a page are joined.
    out = None; res = []
    for l in t.splitlines():
        if re.match(r'\s*\d+ 행 Avatar', l):
            if out is not None: res.append(tuple(out))
            out = []
        elif out is not None:
            if re.match(r'\s*\d+ (행|표)\b', l) or re.search(r'\d+ records|Page \d+ of \d+', l):   # the row has ended
                res.append(tuple(out)); out = None; continue
            m = re.match(r'\s*\d+ 텍스트 (.*)$', l) or re.search(r'Value: (.*)$', l)
            if m: out.append(m.group(1).strip())
    if out: res.append(tuple(out))
    return [r for r in res if len(r) >= 3 and all(re.fullmatch(r'\d+', x) for x in r[:3])]

def rows(t):
    v = vals(t)
    try: i = max(k for k, x in enumerate(v) if x.strip() == 'Last seen')
    except ValueError: return []
    v = [x.strip() for x in v[i + 1:]]
    out, k = [], 0
    # a row is: visits, views, events (three whole numbers in a row), then location, browser, OS, device, last seen
    while k + 2 < len(v):
        if all(re.fullmatch(r'\d+', v[k + j]) for j in range(3)) and (k + 3 >= len(v) or not re.fullmatch(r'\d+', v[k + 3])):
            out.append(int(v[k + 2])); k += 3
        else: k += 1
    return out

if __name__ == '__main__':
    import json
    d = sys.argv[1]
    tot = collections.Counter(); bad = []
    print('day         users  5+  10+  20+  max  uses')
    for f in sorted(glob.glob(f'{d}/*.json')):
        j = json.load(open(f)); r = j['events']; day = os.path.basename(f)[:-5]
        if j.get('records') is not None and len(r) != j['records']: bad.append(f'{day} {len(r)}/{j["records"]}')
        c = (len(r), sum(x >= 5 for x in r), sum(x >= 10 for x in r), sum(x >= 20 for x in r))
        tot.update(dict(zip(('users', 'u5', 'u10', 'u20'), c))); tot['uses'] += sum(r); tot['days'] += 1
        print(f'{day}  {c[0]:5} {c[1]:3} {c[2]:4} {c[3]:4} {max(r, default=0):4} {sum(r):5}')
    print(f'total       {tot["users"]:5} {tot["u5"]:3} {tot["u10"]:4} {tot["u20"]:4}      {tot["uses"]:5}  ({tot["days"]} days)')
    if bad: print('row count differs from Umami\'s records:', ', '.join(bad))
