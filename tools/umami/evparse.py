# evparse.py <tree.txt>… : print the Event/Count table (events page, Chart tab) and the Visitors line
import sys, re
for f in sys.argv[1:]:
    t = open(f).read()
    m = re.search(r'container, Text: (Visitors[^\n]*)', t)
    vals = re.findall(r'(?:Value: |^\s*\d+ 텍스트 )(.*)$', t, re.M)
    i = next((k for k in range(len(vals) - 1) if vals[k] == 'Event' and vals[k + 1] == 'Count'), None)
    out = []
    if i is not None:
        j = i + 2
        while j + 2 < len(vals) and re.fullmatch(r'[\d.]+k?', vals[j + 1]) and re.fullmatch(r'\d+%', vals[j + 2]):
            out.append(f'{vals[j]} {vals[j + 1]}'); j += 3
    print('==', f.split('/')[-1], m.group(1) if m else '', '\n  ', ' | '.join(out))
