# small.sh <win> <image-file-name> : select image, set 작게 + 가운데 정렬
# 2026-12-28: by element, not by position. Chrome's automation infobar ('Chrome이 자동화된 테스트 소프트웨어에 의해 …')
# pushes the page down, and the old clicks at (589,168)/(292,168) landed on the editor's 사진 추가 button: a file sheet
# opened over the editor and every key after it was refused (#188, twice). The selected image shows its own 작게 button
# right after it in the tree, and the editor's image toolbar has 가운데 정렬.
W=$1; N=$2; T=$(cd "$(dirname "$0")" && pwd)
tree() { orca computer get-app-state --app com.google.Chrome --window-id $W --json --no-screenshot; }
I=$(tree | python3 -c "import json,sys,re;t=json.load(sys.stdin)['result']['snapshot']['treeText'];m=re.search(r'(\d+) 이미지 '+re.escape('$N'),t);print(m.group(1) if m else '')")
[ -z "$I" ] && { echo "no image $N"; exit 1; }
python3 $T/c.py $W '-' click --element-index $I >/dev/null; sleep 0.8
read S C <<<"$(tree | python3 -c "
import json,sys,re
t=json.load(sys.stdin)['result']['snapshot']['treeText']; s=c=''
p=t.find(' 이미지 $N')
m=re.search(r'^\s*(\d+) 버튼 작게$', t[p:], re.M) if p>=0 else None
if m: s=m.group(1)
m=re.search(r'^\s*(\d+) 버튼 가운데 정렬$', t, re.M)
if m: c=m.group(1)
print(s or '-', c or '-')")"
[ "$S" = "-" ] && { echo "no 작게 for $N"; exit 1; }
orca computer click --app com.google.Chrome --window-id $W --element-index $S --no-screenshot >/dev/null; sleep 0.8
[ "$C" != "-" ] && { orca computer click --app com.google.Chrome --window-id $W --element-index $C --no-screenshot >/dev/null; sleep 0.8; }
tree | python3 -c "import json,sys; t=json.load(sys.stdin)['result']['snapshot']['treeText']; print('FILE SHEET OPEN' if '시트 열기' in t else 'done')"
