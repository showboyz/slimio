#!/usr/bin/env python3
"""Build the Korean site (public/ko/) from the English pages, and link the two.

The English page is the source of truth for markup and behaviour (element ids,
scripts). This script swaps in Korean text: meta tags, structured data, hero,
tool labels, body copy and FAQ. It also adds hreflang links + a language switch
to both versions and rewrites sitemap.xml.

    python3 tools/gen_ko.py && python3 tools/bump_versions.py

Re-run it after changing an English page. If a UI string it expects is gone,
it stops and tells you which one, so the Korean page never silently drifts.
"""
import glob, html, json, os, re, sys, datetime
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gen_guide_links   # guide cards: marker pairs go in before the Korean build, the cards after
import gen_guide_tools   # the ID photo tool inside photo guides, copied from the Korean tool page once it's built
import gen_measured      # measured results on the PDF size pages, same two-step way
import gen_related   # cross-link blocks: written into the English pages first, translated with COMMON
import lastmod       # sitemap dates that change only when a page's own content does

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "public")
SITE = "https://pdfslimio.com"
TODAY = datetime.date.today().isoformat()

SIZE_PAGES = ["compress-pdf-to-50kb.html", "compress-pdf-to-100kb.html", "compress-pdf-to-200kb.html",
              "compress-pdf-to-300kb.html", "compress-pdf-to-500kb.html", "compress-pdf-to-1mb.html",
              "compress-pdf-to-2mb.html", "compress-pdf-for-email.html"]
PAGES = ["index.html", "merge.html", "split.html", "delete-pages.html", "rotate.html", "organize.html",
         "add-page-numbers.html", "watermark.html", "pdf-to-jpg.html", "jpg-to-pdf.html",
         "sign-pdf.html", "unlock-pdf.html", "receipt-to-pdf.html", "compress-image.html", "compress-image-to-20kb.html", "compress-image-to-50kb.html",
         "compress-image-to-100kb.html", "compress-image-to-200kb.html", "compress-id-photo.html",
         "us-visa-photo.html", "signature-image.html", "stamp-image.html", "heic-to-jpg.html"] + SIZE_PAGES


# English-only pages (no Korean version): listed in the sitemap, no hreflang.
EN_ONLY = ["bank-exam-photo-signature.html", "compress-pdf-to-4mb.html"]

# Hand-written in both languages (public/X.html and public/ko/X.html); gen_ko only links them.
INFO_PAGES = ["about.html", "terms.html", "privacy.html", "contact.html"]

# Korean-only pages (no English version): hand-written in public/ko/, listed in the sitemap, no hreflang.
# neis-byte-counter: NEIS (Korean school records) byte limits exist only in Korea.
KO_ONLY = ["neis-byte-counter.html"]


def en_path(p): return "/" if p == "index.html" else "/" + p
def ko_path(p): return "/ko/" if p == "index.html" else "/ko/" + p


# Size pages kept out of search (robots noindex, follow; not in the sitemap; no hreflang to or from them).
# The pages still work, so links from published blog posts keep landing on a working tool.
# Why (2026-12-08, HANDOFF 2-111): AdSense rejected the site twice for 'Low value content', and these are
# templated near-copies of the same compressor (53-68% of their text shared with siblings) that almost nobody
# visits: Umami 9/9-12/8 = English size pages 1-4 visitors each, these Korean ones 0-9. Google had not even
# crawled some of them ('Discovered - currently not indexed'). Kept in search: the Korean pages with 15+
# visitors in those 90 days - /ko/compress-image-to-50kb 375, -100kb 47, /ko/compress-pdf-for-email 19,
# /ko/compress-pdf-to-300kb 17, /ko/compress-image-to-200kb 15.
NOINDEX = {en_path(p) for p in ["compress-pdf-to-50kb.html", "compress-pdf-to-100kb.html", "compress-pdf-to-200kb.html",
                                "compress-pdf-to-300kb.html", "compress-pdf-to-500kb.html", "compress-pdf-to-1mb.html",
                                "compress-pdf-to-2mb.html", "compress-pdf-to-4mb.html", "compress-pdf-for-email.html",
                                "compress-image-to-20kb.html", "compress-image-to-50kb.html", "compress-image-to-100kb.html",
                                "compress-image-to-200kb.html"]} | \
          {ko_path(p) for p in ["compress-pdf-to-50kb.html", "compress-pdf-to-100kb.html", "compress-pdf-to-200kb.html",
                                "compress-pdf-to-500kb.html", "compress-pdf-to-1mb.html", "compress-pdf-to-2mb.html",
                                "compress-image-to-20kb.html"]}


def set_robots(s, url):
    want = "noindex, follow" if url in NOINDEX else "index, follow"
    return sub1(r'<meta name="robots" content="[^"]*" />', lambda m: f'<meta name="robots" content="{want}" />', s, f"{url} robots")


# --- text shared by many pages (applied wherever it appears) -----------------
COMMON = [
    (">Drop your PDF here<", ">PDF 파일을 여기에 끌어다 놓으세요<"),
    (">Drop PDF files here<", ">PDF 파일들을 여기에 끌어다 놓으세요<"),
    (">Drop image files here<", ">이미지 파일을 여기에 끌어다 놓으세요<"),
    (">or click to browse (select more than one)<", ">또는 클릭해서 여러 파일 선택<"),
    (">or click to browse (JPG, PNG, WebP…)<", ">또는 클릭해서 선택 (JPG, PNG, WebP 등)<"),
    (">or click to browse (JPG, PNG, HEIC…)<", ">또는 클릭해서 선택 (JPG, PNG, HEIC 등)<"),
    (">or click to browse<", ">또는 클릭해서 파일 선택<"),
    ('<a href="/guides/">Guides</a>', '<a href="/ko/guides/">가이드</a>'),
    ("<span>⚡ Instant</span>", "<span>⚡ 빠름</span>"),
    ("<span>🔒 Private</span>", "<span>🔒 안전</span>"),
    ("<span>🆓 Free</span>", "<span>🆓 무료</span>"),
    ("<span>📦 No install</span>", "<span>📦 설치 없음</span>"),
    ("<span>🎯 Hits your size</span>", "<span>🎯 원하는 용량</span>"),
    ('<a href="/">Compress</a>', '<a href="/">PDF 압축</a>'),
    ('<a href="/#tools">All tools</a>', '<a href="/#tools">전체 도구</a>'),
    ('<a href="/#how">How it works</a>', '<a href="/#how">사용 방법</a>'),
    ('<a href="/#pricing">Pricing</a>', '<a href="/#pricing">요금</a>'),
    ("<div>© 2026 SlimIO · Free PDF tools</div>", "<div>© 2026 SlimIO · 무료 PDF 도구</div>"),
    ("<div>Runs in your browser · No signup</div>", "<div>브라우저에서 실행 · 회원가입 없음</div>"),
    ("<div>No signup · Files are never stored</div>", "<div>회원가입 없음 · 파일은 저장되지 않아요</div>"),
    ("<h3>Related tools</h3>", "<h3>다른 PDF 도구</h3>"),
    ("<h3>Compress to another size</h3>", "<h3>다른 용량으로 줄이기</h3>"),
    (">Compress PDF</a>", ">PDF 압축</a>"),
    (">Merge PDF</a>", ">PDF 합치기</a>"),
    (">Split PDF</a>", ">PDF 나누기</a>"),
    (">Remove Pages</a>", ">페이지 삭제</a>"),
    (">Rotate PDF</a>", ">PDF 회전</a>"),
    (">Organize PDF</a>", ">페이지 순서 변경</a>"),
    (">Page Numbers</a>", ">페이지 번호</a>"),
    (">Watermark PDF</a>", ">워터마크</a>"),
    (">PDF to JPG</a>", ">PDF → JPG</a>"),
    (">JPG to PDF</a>", ">JPG → PDF</a>"),
    (">Sign PDF</a>", ">PDF 서명</a>"),
    (">About</a>", ">서비스 소개</a>"),
    (">Terms</a>", ">이용약관</a>"),
    (">Privacy Policy</a>", ">개인정보처리방침</a>"),
    (">Contact</a>", ">문의하기</a>"),
    (">Compress Image</a>", ">사진 용량 줄이기</a>"),
    (">HEIC to JPG</a>", ">HEIC → JPG</a>"),
    (">Compress image (any size)</a>", ">사진 용량 줄이기 (용량 자유)</a>"),
    (">Compress image to 20KB</a>", ">사진 20KB로 줄이기</a>"),
    (">Compress image to 50KB</a>", ">사진 50KB로 줄이기</a>"),
    (">Compress image to 100KB</a>", ">사진 100KB로 줄이기</a>"),
    (">Compress image to 200KB</a>", ">사진 200KB로 줄이기</a>"),
    (">ID / passport photo</a>", ">증명사진 용량 줄이기</a>"),
    (">US visa photo</a>", ">미국 비자 사진</a>"),
    (">Signature image</a>", ">서명 이미지 만들기</a>"),
    (">Signature Image</a>", ">서명 이미지</a>"),
    (">Compress to 100KB</a>", ">100KB로 줄이기</a>"),
    (">Compress to 200KB</a>", ">200KB로 줄이기</a>"),
    (">Compress to 500KB</a>", ">500KB로 줄이기</a>"),
    (">Compress to 1MB</a>", ">1MB로 줄이기</a>"),
    (">Compress to 50KB</a>", ">50KB로 줄이기</a>"),
    (">Compress to 300KB</a>", ">300KB로 줄이기</a>"),
    (">Compress to 2MB</a>", ">2MB로 줄이기</a>"),
    (">Compress for email</a>", ">메일 첨부용으로 줄이기</a>"),
    ("<span>Pages</span>", "<span>페이지</span>"),
    ("↓ Download PDF", "↓ PDF 다운로드"),
    ("↓ Download ZIP", "↓ ZIP 다운로드"),
    (">↓ Download<", ">↓ 다운로드<"),
    ('<label>Quality <span id="qval">', '<label>화질 <span id="qval">'),
    ('<label>Resolution <span id="sval">', '<label>해상도 <span id="sval">'),
]

SIZE_UI = [
    ("Nothing is kept — files are deleted right after compressing.", "파일은 저장되지 않아요. 압축 직후 삭제돼요."),
    ("<label>Target size</label>", "<label>목표 용량</label>"),
    ("SlimIO keeps the best quality that still fits under this size.", "이 용량 안에 들어가는 가장 좋은 화질로 만들어요."),
    (">Compress PDF</button>", ">PDF 압축하기</button>"),
    ("<span>Original</span>", "<span>원래 크기</span>"),
    ("<span>Compressed</span>", "<span>압축 후</span>"),
    ("<span>Target</span>", "<span>목표</span>"),
]

LOCAL_ONLY = "파일은 내 기기 밖으로 나가지 않아요. 브라우저 안에서 {}."

# --- per-page Korean text ------------------------------------------------------
KO = {}

KO["index.html"] = dict(
    title="PDF 용량 줄이기 - 무료 온라인 PDF 압축 | SlimIO",
    desc="PDF 용량을 무료로 줄이세요. 글자는 선명하게 유지하고, 회원가입·설치 없이 바로 압축해요. 100KB·1MB처럼 원하는 용량에 맞추는 것도 돼요.",
    keywords="PDF 용량 줄이기, PDF 압축, PDF 용량 축소, PDF 파일 크기 줄이기, PDF 압축 사이트, 무료 PDF 압축",
    short="PDF 용량 줄이기 | SlimIO",
    app_name="SlimIO PDF 압축",
    app_desc="회원가입 없이 쓰는 무료 온라인 PDF 압축 도구. 글자를 선명하게 유지하면서 PDF 용량을 줄여요.",
    features=["PDF 용량 줄이기", "Ghostscript 서버 압축 (글자 선명)", "기기 안에서만 압축 (파일 업로드 없음)", "회원가입 없음"],
    h1="PDF 용량 줄이기,<br /><b>글자는 선명하게.</b>",
    lead="몇 초 만에 PDF 용량을 줄여요. 글자가 뭉개지지 않게, 무료로, 설치 없이.",
    ui=[
        ('<a href="#tools">Tools</a>', '<a href="#tools">도구</a>'),
        ('<a href="#how">How it works</a>', '<a href="#how">사용 방법</a>'),
        ('<a href="#pricing">Pricing</a>', '<a href="#pricing">요금</a>'),
        ('<a href="#security">Security</a>', '<a href="#security">보안</a>'),
        ('<a href="#tool">Try free</a>', '<a href="#tool">무료로 시작</a>'),
        (">Text stays sharp and selectable. Files are deleted right after compressing.<", ">글자가 선명하고 복사도 그대로 돼요. 파일은 압축 직후 삭제돼요.<"),
        ("<label>Compression</label>", "<label>압축 방식</label>"),
        (">Sharp (recommended) — text stays crisp and selectable<", ">선명하게 (추천) — 글자 선명, 복사 가능<"),
        (">Private — never leaves your device, shrinks the photos inside<", ">기기 안에서만 — 업로드 없음, PDF 속 사진만 줄여요<"),
        ("Best for most PDFs. Files up to 50MB; larger files are compressed in your browser.", "대부분의 PDF에 가장 좋아요. 50MB까지 가능하고, 더 큰 파일은 브라우저에서 압축해요."),
        ("<label>Level</label>", "<label>압축 정도</label>"),
        (">Smallest file — images at 72 dpi<", ">가장 작게 — 이미지 72dpi<"),
        (">Balanced (recommended) — images at 150 dpi<", ">균형 (추천) — 이미지 150dpi<"),
        (">High quality — images at 300 dpi<", ">고화질 — 이미지 300dpi<"),
        (">Smallest — images at 100 dpi<", ">가장 작게 — 이미지 100dpi<"),
        (">High quality — images at 200 dpi<", ">고화질 — 이미지 200dpi<"),
        (">Pages as images — smallest for text-heavy PDFs, text not selectable<", ">페이지를 이미지로 — 글자 많은 PDF를 가장 작게, 글자 선택 불가<"),
        ("Photos and scans inside the PDF are shrunk; text stays sharp and selectable.", "PDF 안의 사진·스캔만 줄여요. 글자는 선명하고 선택도 돼요."),
        (">Print shop — 300 dpi, keeps colour profiles<", ">인쇄소용 — 300dpi, 색 정보 유지<"),
        ("Only images are resampled; text and vector graphics stay sharp at every level.", "줄어드는 건 이미지뿐이에요. 글자와 도형은 어느 단계에서나 선명해요."),
        (">Compress PDF</button>", ">PDF 압축하기</button>"),
        ("<span>Original size</span>", "<span>원래 크기</span>"),
        ("<span>After compression</span>", "<span>압축 후</span>"),
        ("<span>Saved</span>", "<span>줄어든 비율</span>"),
        ("↓ Download compressed PDF", "↓ 압축된 PDF 다운로드"),
        ('<h2 class="sec">How it works</h2>', '<h2 class="sec">사용 방법</h2>'),
        ("Three steps. No account, no install.", "3단계면 끝나요. 가입도 설치도 필요 없어요."),
        (">STEP 1<", ">1단계<"), (">STEP 2<", ">2단계<"), (">STEP 3<", ">3단계<"),
        ("<h3>Drop your PDF</h3>", "<h3>PDF 올리기</h3>"),
        ("Drag a file in, or click to browse. You can pick how strong the compression should be.",
         "파일을 끌어다 놓거나 클릭해서 선택하세요. 압축 강도도 고를 수 있어요."),
        ("<h3>We shrink it</h3>", "<h3>용량 줄이기</h3>"),
        ("SlimIO re-encodes the document to remove dead weight — in your browser or on a fast server.",
         "필요 없는 무게를 덜어 내도록 문서를 다시 저장해요. 브라우저에서도, 빠른 서버에서도 할 수 있어요."),
        ("<h3>Download</h3>", "<h3>다운로드</h3>"),
        ("Get your smaller PDF instantly. See exactly how much you saved before you click.",
         "작아진 PDF를 바로 받으세요. 얼마나 줄었는지 먼저 확인할 수 있어요."),
        ('<h2 class="sec">Private by design</h2>', '<h2 class="sec">처음부터 안전하게</h2>'),
        ("Your files stay yours.", "파일은 온전히 내 것이에요."),
        ("<b>Browser mode</b>Files never leave your device", "<b>브라우저 모드</b>파일이 내 기기 밖으로 나가지 않아요"),
        ("<b>Auto-delete</b>Server files removed after each job", "<b>자동 삭제</b>서버 모드 파일은 처리 직후 삭제돼요"),
        ("<b>No signup</b>No account, ever", "<b>가입 없음</b>계정이 전혀 필요 없어요"),
        ('<h2 class="sec">All PDF tools</h2>', '<h2 class="sec">모든 도구</h2>'),
        ("Free, no signup. Most tools run entirely in your browser.", "무료, 가입 없음. 대부분 브라우저 안에서만 실행돼요."),
        ("<h3>Merge PDF</h3><p>Combine multiple PDFs into one</p>", "<h3>PDF 합치기</h3><p>여러 PDF를 하나로</p>"),
        ("<h3>Split PDF</h3><p>Extract pages or split by range</p>", "<h3>PDF 나누기</h3><p>페이지별로 나누거나 범위 추출</p>"),
        ("<h3>PDF to JPG</h3><p>Convert pages to images</p>", "<h3>PDF → JPG</h3><p>페이지를 이미지로 변환</p>"),
        ("<h3>JPG to PDF</h3><p>Turn images into a PDF</p>", "<h3>JPG → PDF</h3><p>사진을 PDF로 묶기</p>"),
        ("<h3>Receipts to PDF</h3><p>Receipts on A4 pages, under a size limit</p>", "<h3>영수증 PDF</h3><p>A4에 모아 번호 붙이고 용량 맞추기</p>"),
        ("<h3>Remove Pages</h3><p>Delete pages from a PDF</p>", "<h3>페이지 삭제</h3><p>필요 없는 페이지 빼기</p>"),
        ("<h3>Organize PDF</h3><p>Reorder, rotate or delete pages</p>", "<h3>페이지 순서 변경</h3><p>순서 바꾸기 · 회전 · 삭제</p>"),
        ("<h3>Page Numbers</h3><p>Number every page of a PDF</p>", "<h3>페이지 번호</h3><p>모든 페이지에 쪽번호</p>"),
        ("<h3>Watermark PDF</h3><p>Stamp text on every page</p>", "<h3>워터마크</h3><p>대외비 · 사본 문구 넣기</p>"),
        ("<h3>Sign PDF</h3><p>Draw, type or upload a signature</p>", "<h3>PDF 서명</h3><p>그리기 · 이름 · 도장으로 서명</p>"),
        ("<h3>Unlock PDF</h3><p>Remove a password you know</p>", "<h3>PDF 비밀번호 해제</h3><p>아는 암호를 풀어 잠금 없는 사본으로</p>"),
        ("<h3>Compress Image</h3><p>Shrink JPG and PNG photos to any size</p>", "<h3>사진 용량 줄이기</h3><p>JPG · PNG 사진을 원하는 KB로</p>"),
        ("<h3>HEIC to JPG</h3><p>iPhone photos as JPG, many at once</p>", "<h3>HEIC → JPG</h3><p>아이폰 사진을 JPG로, 여러 장 한 번에</p>"),
        ("<h3>ID Photo</h3><p>Crop to passport or ID size, under the KB limit</p>", "<h3>증명사진</h3><p>여권·반명함 규격으로 자르고 용량까지</p>"),
        ("<h3>US Visa Photo</h3><p>600×600 for the DS-160, under 240KB</p>", "<h3>미국 비자 사진</h3><p>DS-160용 600×600 · 240KB 이하</p>"),
        ("<h3>Signature Image</h3><p>Clean JPG or PNG signature, 10–20KB</p>", "<h3>서명 이미지</h3><p>깨끗한 서명 JPG · 투명 PNG, 10~20KB</p>"),
        ("<h3>Stamp Image</h3><p>Stamp photo to a transparent PNG, or a name seal</p>", "<h3>도장 이미지</h3><p>도장 사진 배경 지우기 · 이름 도장 PNG</p>"),
        ("Need an exact size?", "정해진 용량에 맞춰야 하나요?"),
        (">Compress PDF to 50KB</a>", ">PDF 50KB로 줄이기</a>"),
        (">for email</a>", ">메일 첨부용</a>"),
        ('<h2 class="sec">Free to use</h2>', '<h2 class="sec">무료로 쓰세요</h2>'),
        ("No sign-up and no watermark. Open a tool and use it.", "회원가입도 워터마크도 없어요. 도구를 열고 바로 쓰면 돼요."),
        ("<h3>Free</h3>", "<h3>무료</h3>"),
        ("<small> / forever</small>", "<small> / 평생</small>"),
        ("<li>Every tool, up to 20 uses a day</li>", "<li>모든 도구 하루 20회까지</li>"),
        ("<li>Both browser &amp; server mode</li>", "<li>브라우저 · 서버 모드 모두</li>"),
        ("<li>No account needed</li>", "<li>계정 필요 없음</li>"),
        (">Start free</button>", ">무료로 시작</button>"),
        ("<div>© 2026 SlimIO · Shrink PDF fast</div>", "<div>© 2026 SlimIO · PDF 용량 줄이기</div>"),
        ("<div>Ghostscript-powered · Files are never stored</div>", "<div>Ghostscript 기반 · 파일은 저장되지 않아요</div>"),
    ],
    content="""
      <h2>PDF 용량 줄이는 방법</h2>
      <ul>
          <li><b>1. PDF 올리기.</b> 파일을 끌어다 놓거나 클릭해서 선택하세요.</li>
          <li><b>2. 압축 방식 고르기.</b> 기본값인 <b>선명하게</b>는 글자를 그대로 두고 사진을 줄여요. 파일을 밖으로 보내고 싶지 않다면 <b>기기 안에서만</b>을 고르세요.</li>
          <li><b>3. 다운로드.</b> 얼마나 줄었는지 확인하고 바로 받으세요.</li>
      </ul>
      <h3>PDF 용량이 큰 이유</h3>
      <p>PDF가 무거운 가장 큰 이유는 이미지예요. 스캔한 문서, 사진이 들어간 보고서, 고해상도 이미지가 그대로 들어간 발표 자료는 수십 MB가 되기 쉬워요. SlimIO는 글자와 도형은 그대로 두고, 이미지를 화면이나 인쇄에 충분한 해상도로 다시 저장해서 용량을 줄여요.</p>
      <h3>'선명하게'와 '기기 안에서만'</h3>
      <p><b>선명하게</b>는 파일을 서버로 보내 Ghostscript로 압축해요. 글자와 도형은 선명하게 남고 복사도 그대로 되며, 글꼴까지 정리해서 글자 위주 PDF도 줄어요. 서버로 보낸 파일은 결과를 돌려준 직후 삭제해요. <b>기기 안에서만</b>은 파일이 내 기기 밖으로 나가지 않아요. 브라우저가 PDF 속 사진만 줄이고 글자는 그대로 둬요.</p>
      <h3>정해진 용량에 맞춰야 한다면</h3>
      <p>채용·공공기관 사이트처럼 “100KB 이하”, “1MB 이하” 제한이 있다면 <a href="/ko/compress-pdf-to-100kb.html">PDF 100KB로 줄이기</a>나 <a href="/ko/compress-pdf-to-1mb.html">1MB로 줄이기</a>를 쓰세요. 목표 용량 안에 들어가는 가장 좋은 화질을 자동으로 찾아 줘요. 메일로 보낼 PDF라면 <a href="/ko/compress-pdf-for-email.html">메일 첨부용으로 줄이기</a>가 편해요.</p>
      <p>압축하면 무엇이 바뀌고 무엇이 그대로인지, 정해진 용량에 맞추는 순서는 <a href="/ko/guides/pdf-compression-explained.html">PDF 용량 줄이기 원리</a>에 자세히 정리했어요. 아이폰·맥 기본 기능(미리보기, 단축어)과 직접 비교한 결과는 <a href="/ko/guides/iphone-mac-pdf-size.html">아이폰·맥에서 PDF 용량 줄이기</a>에 있어요.</p>""",
    faq_title="PDF 용량 줄이기",
    faq=[
        ("PDF 용량 줄이기는 정말 무료인가요?", "네. 회원가입 없이 하루 20회까지 무료로 쓸 수 있어요. 결과 파일에 워터마크도 붙지 않아요."),
        ("파일이 서버에 남지 않나요?", "'기기 안에서만'을 고르면 파일이 아예 서버로 가지 않아요. 기본값인 '선명하게'는 압축을 위해 파일을 보내지만, 결과를 돌려준 직후 바로 삭제해요."),
        ("압축했는데 용량이 거의 안 줄었어요.", "글자 위주의 PDF는 이미 작아서 더 줄일 여지가 적어요. 스캔본이나 사진이 많은 PDF일수록 많이 줄어요. '선명하게'에서 단계를 ‘가장 작게’로 고르면 가장 작게 만들 수 있어요."),
        ("휴대폰에서도 되나요?", "네. 아이폰, 갤럭시 등 휴대폰 브라우저에서도 똑같이 쓸 수 있어요. 앱을 설치할 필요가 없어요."),
        ("압축하면 글자가 흐려지나요?", "아니요. 두 방식 모두 PDF 속 사진만 줄이고 글자와 도형은 그대로 둬서 선명하게 유지돼요. 단, '기기 안에서만'의 '페이지를 이미지로' 단계는 페이지 전체를 그림으로 바꾸기 때문에 글자가 약간 부드러워지고 복사가 안 돼요."),
    ],
)

KO["merge.html"] = dict(
    title="PDF 합치기 - 여러 PDF 파일 하나로 무료 병합 | SlimIO",
    desc="여러 PDF 파일을 원하는 순서대로 하나로 합치세요. 회원가입 없이 무료이고, 파일은 브라우저 안에서만 처리돼 서버로 올라가지 않아요.",
    keywords="PDF 합치기, PDF 병합, PDF 파일 합치기, 여러 PDF 하나로, PDF 합치기 사이트, 무료 PDF 병합",
    short="PDF 합치기 | SlimIO",
    app_name="SlimIO PDF 합치기",
    app_desc="여러 PDF를 원하는 순서대로 하나로 합치는 무료 도구. 브라우저에서 처리돼 파일이 업로드되지 않아요.",
    features=["PDF 합치기", "합치는 순서 변경", "브라우저에서 처리 (업로드 없음)", "회원가입 없음"],
    h1="여러 PDF를<br /><b>하나로 합치기.</b>",
    lead="파일을 올리고 순서를 정한 뒤 합치기만 누르세요. 무료로, 설치 없이 브라우저에서 바로.",
    ui=[
        ('<a href="/merge.html">Merge</a>', '<a href="/merge.html">PDF 합치기</a>'),
        ("Files never leave your device — merging happens locally in your browser.", LOCAL_ONLY.format("합쳐요")),
        (">Merge PDFs</button>", ">PDF 합치기</button>"),
        ("<span>Files merged</span>", "<span>합친 파일</span>"),
        ("<span>Pages total</span>", "<span>전체 페이지</span>"),
        ("<span>Combined size</span>", "<span>합친 파일 크기</span>"),
        ("↓ Download merged PDF", "↓ 합친 PDF 다운로드"),
    ],
    content="""
      <h2>PDF 합치는 방법</h2>
      <ul>
          <li><b>1. PDF 올리기.</b> 합칠 파일을 한꺼번에 선택하거나 끌어다 놓으세요.</li>
          <li><b>2. 순서 정하기.</b> ▲ ▼ 버튼으로 순서를 바꾸고, ✕로 뺄 수 있어요.</li>
          <li><b>3. 합치기.</b> 하나로 합쳐진 PDF를 받으세요.</li>
      </ul>
      <h3>이럴 때 쓰세요</h3>
      <p>지원서와 증빙 서류를 한 파일로 제출해야 할 때, 여러 번 나눠 스캔한 문서를 하나로 묶을 때, 매달 받는 명세서나 영수증을 한 파일로 정리할 때 편해요.</p>
      <h3>직접 해 봤어요: 증명서와 스캔본 합치기</h3>
      <p>2026년 12월 10일, 맥북 프로(M4 Pro)의 크롬에서 시험용으로 만든 가짜 서류를 합쳐 봤어요. 크롬에서 PDF로 저장한 1쪽짜리 재직·경력증명서 2개(한글 글꼴이 들어 있어요), 같은 방식으로 만든 10쪽 보고서, 그리고 휴대폰 스캔처럼 A4 300dpi 사진 4장으로 만든 PDF예요.</p>
      <div class="table-wrap"><table>
          <tr><th>합친 파일</th><th>원래 크기의 합</th><th>합친 결과</th></tr>
          <tr><td>증명서 2개</td><td>195.6KB</td><td>111.4KB (2쪽)</td></tr>
          <tr><td>증명서 2개 + 스캔 4쪽</td><td>4.05MB</td><td>3.97MB (6쪽)</td></tr>
          <tr><td>보고서 10쪽 + 증명서 2개</td><td>458.8KB</td><td>293.9KB (12쪽)</td></tr>
      </table></div>
      <p>합치기 버튼을 누르고 결과가 나오기까지 0.1~0.2초였고, 합친 파일에서도 ‘재직하고 있음을 증명합니다’, ‘회계 및 세무 관리’ 같은 문장이 그대로 검색됐어요. 크롬에서 만든 PDF는 합친 파일을 새로 저장하는 과정에서 PDF 안의 구조 정보가 압축돼 오히려 작아졌어요. 증명서마다 들어 있던 글꼴은 하나로 합쳐지지 않고 각각 남아요. 스캔은 사진 데이터가 대부분이라 크기가 거의 그대로였어요. 스캔본을 합친 파일이 제출 제한을 넘는다면 합치기만으로는 줄지 않아요.</p>
      <h3>합친 뒤 용량이 크다면</h3>
      <p>합친 파일이 업로드 제한보다 크다면 <a href="/ko/">PDF 용량 줄이기</a>로 줄이거나, <a href="/ko/compress-pdf-to-1mb.html">1MB로 줄이기</a>처럼 목표 용량에 맞춰 보세요. 페이지 단위로 순서를 바꾸려면 <a href="/ko/organize.html">페이지 순서 변경</a>을 쓰세요.</p>""",
    faq_title="PDF 합치기",
    faq=[
        ("PDF 합치기는 무료인가요?", "네, 회원가입 없이 무료예요. 하루 20회까지 쓸 수 있고, 결과 파일에 워터마크도 붙지 않아요."),
        ("몇 개까지 합칠 수 있나요?", "개수 제한은 없어요. 다만 브라우저에서 처리하기 때문에 아주 큰 파일을 많이 합치면 기기 사양에 따라 느려질 수 있어요."),
        ("파일이 서버로 올라가나요?", "아니요. 합치기는 브라우저 안에서만 처리돼서 파일이 서버로 가지 않아요."),
        ("합치는 순서를 바꿀 수 있나요?", "네. 목록의 ▲ ▼ 버튼으로 순서를 바꾼 뒤 합치면 돼요."),
        ("암호가 걸린 PDF도 합칠 수 있나요?", "열람 암호가 걸린 PDF는 열 수 없어서 합칠 수 없어요. 암호를 해제한 파일로 다시 시도해 주세요."),
    ],
)

KO["split.html"] = dict(
    title="PDF 나누기 - PDF 분할·페이지 추출 무료 | SlimIO",
    desc="PDF를 한 페이지씩 나누거나 원하는 페이지만 뽑아 새 PDF로 저장하세요. 회원가입 없이 무료이고, 파일은 브라우저 안에서만 처리돼요.",
    keywords="PDF 나누기, PDF 분할, PDF 페이지 추출, PDF 자르기, PDF 페이지 분리, PDF 쪼개기",
    short="PDF 나누기 | SlimIO",
    app_name="SlimIO PDF 나누기",
    app_desc="PDF를 페이지별로 나누거나 원하는 범위만 추출하는 무료 도구. 브라우저에서 처리돼 파일이 업로드되지 않아요.",
    features=["PDF 페이지별 분할", "페이지 범위 추출", "브라우저에서 처리 (업로드 없음)", "회원가입 없음"],
    h1="PDF 나누기,<br /><b>필요한 페이지만.</b>",
    lead="한 페이지씩 나누거나, 원하는 페이지만 골라 새 PDF로. 무료로, 설치 없이 브라우저에서 바로.",
    ui=[
        ('<a href="/split.html">Split</a>', '<a href="/split.html">PDF 나누기</a>'),
        ("File never leaves your device — splitting happens locally in your browser.", LOCAL_ONLY.format("나눠요")),
        ("<label>Split mode</label>", "<label>나누는 방식</label>"),
        (">Each page as its own PDF (ZIP)<", ">한 페이지씩 각각 PDF로 (ZIP)<"),
        (">Extract a page range (single PDF)<", ">원하는 페이지만 뽑아 PDF 하나로<"),
        ('<label>Pages <span class="hint" style="display:inline;">e.g. 1-3, 5, 8-10</span></label>',
         '<label>페이지 <span class="hint" style="display:inline;">예: 1-3, 5, 8-10</span></label>'),
        ("Comma-separated. Ranges use a dash (e.g. <code>1-3</code>).", "쉼표로 구분하고, 범위는 하이픈(-)으로 적어요. (예: <code>1-3</code>)"),
        ("<label>Total pages</label>", "<label>전체 페이지</label>"),
        (">Split PDF</button>", ">PDF 나누기</button>"),
    ],
    content="""
      <h2>PDF 나누는 방법</h2>
      <ul>
          <li><b>1. PDF 올리기.</b> 나눌 파일을 끌어다 놓거나 클릭해서 선택하세요.</li>
          <li><b>2. 방식 고르기.</b> 모든 페이지를 한 장씩 나누려면 “한 페이지씩”, 일부만 필요하면 “원하는 페이지만”을 고르고 <code>1-3, 5</code>처럼 적으세요.</li>
          <li><b>3. 다운로드.</b> 한 페이지씩 나눈 파일은 ZIP으로, 뽑은 페이지는 PDF 하나로 받아요.</li>
      </ul>
      <h3>이럴 때 쓰세요</h3>
      <p>두꺼운 서류에서 제출할 페이지만 떼어 낼 때, 여러 사람의 서류가 한 번에 스캔된 파일을 사람별로 나눌 때, 너무 커서 한 번에 올라가지 않는 PDF를 나눠 올릴 때 편해요.</p>
      <h3>직접 해 봤어요: 1쪽만 뽑으면 얼마나 작아질까</h3>
      <p>2026년 12월 10일, 맥북 프로(M4 Pro)의 크롬에서 시험용 예시 파일 두 개를 나눠 봤어요. 크롬에서 PDF로 저장한 10쪽짜리 한글 보고서(263.2KB)와, 휴대폰 스캔처럼 A4 300dpi 사진 4장으로 만든 PDF(3.86MB)예요.</p>
      <div class="table-wrap"><table>
          <tr><th>나눈 방식</th><th>결과</th></tr>
          <tr><td>보고서에서 1쪽만</td><td>137.4KB (원본의 52%)</td></tr>
          <tr><td>보고서에서 1~3쪽</td><td>150.8KB (원본의 57%)</td></tr>
          <tr><td>보고서를 한 페이지씩 (ZIP)</td><td>PDF 10개, 하나에 105~137KB, 모두 더하면 1.15MB</td></tr>
          <tr><td>스캔에서 1쪽만</td><td>997.8KB (원본의 25%)</td></tr>
      </table></div>
      <p>스캔은 뽑은 쪽 수만큼 줄었지만, 글자로 된 보고서는 1쪽만 뽑아도 절반 넘게 남았어요. 문서 전체에 쓰인 한글 글꼴 데이터가 나눈 파일마다 통째로 따라가기 때문이에요. 그래서 한 페이지씩 나눈 10개를 더하면 원본의 4배가 넘었어요. 뽑은 쪽의 글자는 그대로 검색됐고, 1쪽 뽑기는 0.1초, 10쪽을 ZIP으로 나누기는 0.8초 걸렸어요. 업로드 용량 때문에 나누는 거라면, 글자 PDF는 쪽 수에 비례해 작아지지 않는다는 점을 알아 두세요.</p>
      <h3>페이지를 빼고 싶다면</h3>
      <p>필요한 페이지를 고르는 대신 필요 없는 페이지를 지우고 싶다면 <a href="/ko/delete-pages.html">페이지 삭제</a>를, 순서까지 바꾸려면 <a href="/ko/organize.html">페이지 순서 변경</a>을 쓰세요.</p>
      <h3>페이지 범위 쓰는 법</h3>
      <p>페이지는 쉼표로 나누고, 범위는 하이픈으로 써요. <code>1-3</code>은 1·2·3쪽, <code>1, 4, 7-9</code>는 1·4·7·8·9쪽이에요. 페이지는 원래 순서와 화질 그대로 복사돼서 글자도 그대로 선택돼요. 몇 장만 빼고 나머지를 남기려면 <a href="/ko/delete-pages.html">페이지 삭제</a>가 더 빨라요.</p>
      <h3>이럴 때 쓰세요</h3>
      <p>증명서 12쪽 중 첫 장만 내야 할 때, 40쪽 스캔본이 업로드 칸 하나에 안 들어가서 나눠 올려야 할 때, 스캐너가 여러 서류를 한 파일로 저장해 버렸을 때 편해요.</p>""",
    faq_title="PDF 나누기",
    faq=[
        ("PDF 나누기는 무료인가요?", "네, 회원가입 없이 무료예요. 하루 20회까지 쓸 수 있어요."),
        ("특정 페이지만 뽑을 수 있나요?", "네. “원하는 페이지만 뽑아 PDF 하나로”를 고르고 1-3, 5, 8-10처럼 적으면 그 페이지만 새 PDF로 저장돼요."),
        ("한 페이지씩 나누면 어떻게 받나요?", "페이지마다 PDF 파일이 하나씩 만들어지고, 모두 ZIP 파일 하나로 묶여서 받아요."),
        ("파일이 서버로 올라가나요?", "아니요. 나누기는 브라우저 안에서만 처리돼서 파일이 서버로 가지 않아요."),
        ("나눈 파일의 화질이 떨어지나요?", "아니요. 페이지를 그대로 옮기기만 해서 화질과 글자는 원본과 똑같아요."),
    ],
)

KO["delete-pages.html"] = dict(
    title="PDF 페이지 삭제 - 필요 없는 페이지 빼기 무료 | SlimIO",
    desc="PDF에서 필요 없는 페이지를 번호로 골라 삭제하세요. 회원가입 없이 무료이고, 파일은 브라우저 안에서만 처리돼 서버로 올라가지 않아요.",
    keywords="PDF 페이지 삭제, PDF 페이지 빼기, PDF 페이지 제거, PDF 특정 페이지 삭제, PDF 빈 페이지 삭제",
    short="PDF 페이지 삭제 | SlimIO",
    app_name="SlimIO PDF 페이지 삭제",
    app_desc="PDF에서 원하는 페이지를 번호로 골라 삭제하는 무료 도구. 브라우저에서 처리돼 파일이 업로드되지 않아요.",
    features=["PDF 페이지 삭제", "범위로 한 번에 삭제", "브라우저에서 처리 (업로드 없음)", "회원가입 없음"],
    h1="PDF 페이지 삭제,<br /><b>필요한 것만 남기기.</b>",
    lead="지울 페이지 번호만 적으면 끝. 무료로, 설치 없이 브라우저에서 바로.",
    ui=[
        ('<a href="/delete-pages.html">Remove Pages</a>', '<a href="/delete-pages.html">페이지 삭제</a>'),
        ("File never leaves your device — editing happens locally in your browser.", LOCAL_ONLY.format("편집해요")),
        ('<label>Pages to remove <span class="hint" style="display:inline;">e.g. 1, 3, 5-7</span></label>',
         '<label>삭제할 페이지 <span class="hint" style="display:inline;">예: 1, 3, 5-7</span></label>'),
        ("Comma-separated. Ranges use a dash (e.g. <code>5-7</code>).", "쉼표로 구분하고, 범위는 하이픈(-)으로 적어요. (예: <code>5-7</code>)"),
        (">Remove pages</button>", ">페이지 삭제하기</button>"),
        ("<span>Pages removed</span>", "<span>삭제한 페이지</span>"),
        ("<span>Pages left</span>", "<span>남은 페이지</span>"),
        ("<span>New size</span>", "<span>새 파일 크기</span>"),
    ],
    content="""
      <h2>PDF 페이지 삭제하는 방법</h2>
      <ul>
          <li><b>1. PDF 올리기.</b> 편집할 파일을 끌어다 놓거나 클릭해서 선택하세요.</li>
          <li><b>2. 페이지 번호 적기.</b> <code>1, 3, 5-7</code>처럼 쉼표와 하이픈으로 지울 페이지를 적으세요.</li>
          <li><b>3. 다운로드.</b> 선택한 페이지가 빠진 PDF를 받으세요.</li>
      </ul>
      <h3>이럴 때 쓰세요</h3>
      <p>스캔할 때 같이 들어간 빈 페이지를 뺄 때, 제출하면 안 되는 개인정보 페이지를 지울 때, 긴 보고서에서 부록만 덜어 낼 때 편해요. 페이지가 줄면 파일 용량도 함께 줄어요.</p>
      <h3>직접 해 봤어요: 페이지를 지우면 용량이 줄까</h3>
      <p>2026년 12월 10일, 맥북 프로(M4 Pro)의 크롬에서 시험용 예시 파일 두 개로 해 봤어요. 휴대폰 스캔처럼 A4 300dpi 사진 4장으로 만든 PDF(3.86MB)와, 크롬에서 PDF로 저장한 10쪽짜리 한글 보고서(263.2KB)예요.</p>
      <div class="table-wrap"><table>
          <tr><th>해 본 것</th><th>남은 쪽</th><th>결과 크기</th></tr>
          <tr><td>스캔에서 2~4쪽 삭제</td><td>1쪽</td><td>997.8KB</td></tr>
          <tr><td>스캔에서 4쪽 삭제</td><td>3쪽</td><td>2.90MB</td></tr>
          <tr><td>보고서에서 6~10쪽 삭제</td><td>5쪽</td><td>160.1KB</td></tr>
      </table></div>
      <p>삭제는 0.15초 안에 끝났고, 남은 쪽의 글자도 그대로 검색됐어요. 스캔은 쪽마다 사진이 한 장씩이라 지운 만큼 크기가 거의 그대로 줄었어요(4쪽 중 1쪽만 남기면 약 4분의 1). 글자로 된 보고서는 쪽을 절반 지워도 160.1KB로 약 60%가 남았어요. 글꼴 데이터는 남은 쪽들이 함께 쓰기 때문이에요. 지운 쪽은 파일 안에 남지 않아요. 남길 쪽만 새 파일에 옮겨 담아서, 지운 쪽의 사진과 글자는 결과 파일에 들어가지 않아요.</p>
      <h3>어떤 페이지인지 보면서 지우고 싶다면</h3>
      <p>페이지 번호가 헷갈린다면 미리보기를 보며 지울 수 있는 <a href="/ko/organize.html">페이지 순서 변경</a>을 쓰세요. 반대로 필요한 페이지만 뽑으려면 <a href="/ko/split.html">PDF 나누기</a>가 편해요.</p>
      <h3>지울 페이지 쓰는 법</h3>
      <p>쉼표로 페이지를 나누고 범위는 하이픈으로 써요. <code>2</code>는 2쪽, <code>2, 5</code>는 2쪽과 5쪽, <code>3-6</code>은 3~6쪽을 지워요. 전체 페이지 수가 표시되니 지우기 전에 확인하세요. 원본은 그대로 두고 새 파일을 내려받아요.</p>
      <h3>페이지를 빼면 좋은 점</h3>
      <p>빈 페이지나 표지, 부록을 빼면 용량 제한을 맞추기 쉬워지고, 받는 사람에게 필요 없는 개인정보가 담긴 페이지를 빼서 보낼 수 있어요. 남은 페이지는 다시 그리지 않아서 화질 그대로예요.</p>""",
    faq_title="PDF 페이지 삭제",
    faq=[
        ("PDF 페이지 삭제는 무료인가요?", "네, 회원가입 없이 무료예요. 하루 20회까지 쓸 수 있어요."),
        ("여러 페이지를 한 번에 지울 수 있나요?", "네. 1, 3, 5-7처럼 쉼표로 구분하고 범위는 하이픈으로 적으면 한 번에 지워져요."),
        ("모든 페이지를 지울 수 있나요?", "아니요. 빈 파일이 되기 때문에 최소 한 페이지는 남아야 해요."),
        ("파일이 서버로 올라가나요?", "아니요. 브라우저 안에서만 처리돼서 파일이 서버로 가지 않아요."),
        ("남은 페이지의 화질이 떨어지나요?", "아니요. 남은 페이지는 원본 그대로예요. 지운 페이지만 빠져요."),
    ],
)

KO["rotate.html"] = dict(
    title="PDF 회전 - PDF 페이지 방향 돌리기 무료 | SlimIO",
    desc="옆으로 누운 PDF를 90°, 180°, 270° 돌려서 바로잡으세요. 회원가입 없이 무료이고, 파일은 브라우저 안에서만 처리돼 서버로 올라가지 않아요.",
    keywords="PDF 회전, PDF 돌리기, PDF 방향 바꾸기, PDF 페이지 회전, PDF 가로 세로 변경",
    short="PDF 회전 | SlimIO",
    app_name="SlimIO PDF 회전",
    app_desc="PDF의 모든 페이지를 90°, 180°, 270° 회전하는 무료 도구. 브라우저에서 처리돼 파일이 업로드되지 않아요.",
    features=["PDF 회전", "90° · 180° · 270°", "브라우저에서 처리 (업로드 없음)", "회원가입 없음"],
    h1="PDF 회전,<br /><b>바른 방향으로.</b>",
    lead="옆으로 누운 PDF를 한 번에 돌려요. 무료로, 설치 없이 브라우저에서 바로.",
    ui=[
        ('<a href="/rotate.html">Rotate</a>', '<a href="/rotate.html">PDF 회전</a>'),
        ("File never leaves your device — rotation happens locally in your browser.", LOCAL_ONLY.format("회전해요")),
        ("<label>Rotation</label>", "<label>회전 각도</label>"),
        (">No rotate<", ">회전 안 함<"),
        (">90° clockwise<", ">시계 방향 90°<"),
        (">270° (90° counter-clockwise)<", ">270° (반시계 방향 90°)<"),
        ("Every page is rotated by the same amount.", "모든 페이지가 같은 각도로 회전해요."),
        ("<label>Pages in this PDF</label>", "<label>이 PDF의 페이지 수</label>"),
        (">Rotate PDF</button>", ">PDF 회전하기</button>"),
        ("<span>Rotated</span>", "<span>회전</span>"),
    ],
    content="""
      <h2>PDF 회전하는 방법</h2>
      <ul>
          <li><b>1. PDF 올리기.</b> 돌릴 파일을 끌어다 놓거나 클릭해서 선택하세요.</li>
          <li><b>2. 각도 고르기.</b> 시계 방향 90°, 180°, 270° 중에서 고르세요. 모든 페이지가 같은 각도로 돌아가요.</li>
          <li><b>3. 다운로드.</b> 바로잡힌 PDF를 받으세요.</li>
      </ul>
      <h3>스캔한 PDF가 옆으로 누워 있다면</h3>
      <p>스캐너나 휴대폰 스캔 앱은 가로로 놓인 문서를 옆으로 누운 채 저장하는 경우가 많아요. 90°나 270°로 돌리면 대부분 바로잡혀요. 거꾸로 뒤집혀 있다면 180°를 고르세요.</p>
      <h3>직접 해 봤어요: 돌리면 크기가 바뀔까</h3>
      <p>2026년 12월 10일, 맥북 프로(M4 Pro)의 크롬에서 시험용 예시 파일 두 개를 시계 방향 90°로 돌려 봤어요.</p>
      <div class="table-wrap"><table>
          <tr><th>파일</th><th>크기 (전 → 후)</th><th>걸린 시간</th></tr>
          <tr><td>휴대폰 스캔처럼 A4 300dpi 사진 4장으로 만든 PDF</td><td>3.86MB → 3.86MB</td><td>0.06초</td></tr>
          <tr><td>크롬에서 PDF로 저장한 10쪽 한글 보고서</td><td>263.2KB → 182.7KB</td><td>0.15초</td></tr>
      </table></div>
      <p>두 파일 모두 모든 쪽의 방향 값만 90°로 바뀌었어요. 스캔은 차이가 325바이트뿐이라 사실상 그대로였어요. 보고서가 작아진 건 회전 때문이 아니라, 돌린 파일을 새로 저장하면서 PDF 안의 구조 정보가 압축됐기 때문이에요. 180°로 돌려도 똑같이 182.7KB였어요. 돌린 보고서에서 글자를 뽑아 보니 ‘사업 개요’, ‘신규 고객’ 같은 문장이 빠짐없이 남아 있었어요. 글자를 그림으로 바꾸지 않으니 돌린 뒤에도 검색할 수 있어요.</p>
      <h3>한 페이지만 돌리고 싶다면</h3>
      <p>이 도구는 모든 페이지를 같이 돌려요. 특정 페이지만 돌리려면 미리보기에서 페이지별로 회전할 수 있는 <a href="/ko/organize.html">페이지 순서 변경</a>을 쓰세요. 돌린 뒤 용량을 줄이려면 <a href="/ko/">PDF 압축</a>을 쓰면 돼요.</p>
      <h3>화질 손실 없이 돌려요</h3>
      <p>회전은 페이지를 다시 그리지 않아요. PDF는 페이지마다 방향을 설정값으로 갖고 있는데, 이 도구는 그 값만 바꿔요. 그래서 글자·이미지·화질이 그대로고, 글자도 그대로 선택되고, 용량도 거의 안 변해요. 서명한 문서나 스캔본에도 안심하고 쓸 수 있어요.</p>
      <h3>몇 장만 돌아가 있다면</h3>
      <p>이 도구는 모든 페이지를 같은 각도로 돌려요. 세로 보고서 중간의 가로 표처럼 일부만 돌리려면 페이지마다 회전 버튼이 있는 <a href="/ko/organize.html">페이지 순서 변경</a>을 쓰세요.</p>""",
    faq_title="PDF 회전",
    faq=[
        ("PDF 회전은 무료인가요?", "네, 회원가입 없이 무료예요. 하루 20회까지 쓸 수 있어요."),
        ("한 페이지만 돌릴 수 있나요?", "이 도구는 모든 페이지를 같이 돌려요. 한 페이지만 돌리려면 페이지 순서 변경 도구에서 페이지마다 ↻ 버튼을 누르세요."),
        ("회전하면 화질이 떨어지나요?", "아니요. 페이지의 방향 정보만 바꾸기 때문에 화질과 글자는 원본과 똑같아요."),
        ("파일이 서버로 올라가나요?", "아니요. 브라우저 안에서만 처리돼서 파일이 서버로 가지 않아요."),
        ("PDF가 왜 옆으로 누워서 저장되나요?", "스캐너나 스캔 앱이 가로 방향 문서를 그대로 저장하면 옆으로 누워 보여요. 90°나 270°로 돌리면 대부분 해결돼요."),
    ],
)

KO["organize.html"] = dict(
    title="PDF 페이지 순서 바꾸기 - 정렬·회전·삭제 무료 | SlimIO",
    desc="PDF 페이지를 미리보기로 보면서 끌어다 순서를 바꾸고, 한 페이지씩 회전하거나 삭제하세요. 회원가입 없이 무료, 브라우저에서 처리돼요.",
    keywords="PDF 페이지 순서 바꾸기, PDF 순서 변경, PDF 페이지 이동, PDF 페이지 정렬, PDF 한 페이지만 회전",
    short="PDF 페이지 순서 바꾸기 | SlimIO",
    app_name="SlimIO PDF 페이지 순서 변경",
    app_desc="미리보기를 보며 PDF 페이지 순서를 바꾸고, 페이지별로 회전·삭제하는 무료 도구. 브라우저에서 처리돼 파일이 업로드되지 않아요.",
    features=["페이지 순서 변경", "페이지별 회전", "페이지 삭제", "미리보기", "브라우저에서 처리 (업로드 없음)"],
    h1="PDF 페이지 순서,<br /><b>보면서 바꾸기.</b>",
    lead="모든 페이지를 미리보기로 보면서 순서를 바꾸고, 한 장씩 회전하거나 지워요. 무료로, 설치 없이.",
    ui=[
        ('<a href="/organize.html">Organize</a>', '<a href="/organize.html">페이지 순서 변경</a>'),
        ("File never leaves your device — pages are rearranged locally in your browser.", LOCAL_ONLY.format("순서를 바꿔요")),
        ('<label>Pages <span id="pagecount"></span></label>', '<label>페이지 <span id="pagecount"></span></label>'),
        ("Drag to reorder, or use ← → · ↻ rotates one page · ✕ removes it.", "끌어다 놓거나 ← → 로 순서를 바꿔요 · ↻ 한 페이지만 회전 · ✕ 삭제"),
        (">Save PDF</button>", ">PDF 저장하기</button>"),
        ("<span>Size</span>", "<span>크기</span>"),
    ],
    content="""
      <h2>PDF 페이지 순서 바꾸는 방법</h2>
      <ul>
          <li><b>1. PDF 올리기.</b> 파일을 올리면 모든 페이지가 미리보기로 나와요.</li>
          <li><b>2. 정리하기.</b> 페이지를 끌어다 옮기거나 ← → 버튼을 누르세요. ↻로 그 페이지만 돌리고, ✕로 지울 수 있어요.</li>
          <li><b>3. 저장하기.</b> PDF 저장하기를 눌러 정리된 파일을 받으세요.</li>
      </ul>
      <h3>순서가 뒤섞인 스캔본 정리</h3>
      <p>양면 스캔이나 여러 번 나눠 스캔한 문서는 페이지 순서가 뒤섞이거나 일부만 거꾸로 저장되기 쉬워요. 미리보기로 확인하면서 바로잡을 수 있어요.</p>
      <h3>직접 해 봤어요: 순서 바꾸기 · 한 쪽만 회전 · 빼기</h3>
      <p>2026년 12월 10일, 맥북 프로(M4 Pro)의 크롬에서 시험용 예시 파일 두 개로 해 봤어요. 크롬에서 PDF로 저장한 10쪽짜리 한글 보고서(263.2KB)와, 휴대폰 스캔처럼 A4 300dpi 사진 4장으로 만든 PDF(3.86MB)예요.</p>
      <div class="table-wrap"><table>
          <tr><th>해 본 것</th><th>크기 (전 → 후)</th><th>저장 시간</th></tr>
          <tr><td>보고서: 10쪽을 ←로 맨 앞에, 한 쪽만 ↻</td><td>263.2KB → 183.1KB</td><td>0.13초</td></tr>
          <tr><td>스캔: 2쪽을 ✕, 1쪽을 ↻</td><td>3.86MB → 1.94MB</td><td>0.07초</td></tr>
          <tr><td>스캔: 아무것도 바꾸지 않고 저장</td><td>3.86MB → 3.86MB</td><td>0.06초</td></tr>
      </table></div>
      <p>미리보기는 10쪽짜리도 0.1초쯤이면 다 떴어요. 저장한 보고서는 원래 10쪽이 맨 앞에 오고 ↻를 누른 한 쪽만 돌아가 있었고, 문장도 그대로 검색됐어요. ✕로 뺀 쪽은 사진 데이터까지 파일에서 빠져서 스캔이 절반 크기가 됐어요. 보고서가 작아진 건 순서를 바꿔서가 아니라, 새 파일로 저장하는 과정에서 PDF 안의 구조 정보가 압축됐기 때문이에요.</p>
      <h3>정리한 다음에는</h3>
      <p>정리가 끝났다면 <a href="/ko/add-page-numbers.html">페이지 번호</a>를 넣거나 <a href="/ko/">PDF 용량 줄이기</a>로 용량을 줄여 보세요. 여러 파일을 먼저 합쳐야 한다면 <a href="/ko/merge.html">PDF 합치기</a>를 쓰세요.</p>
      <h3>이럴 때 쓰세요</h3>
      <p>양면 스캔이 앞면만 쭉, 뒷면만 쭉 저장됐을 때 읽는 순서로 되돌리거나, 여러 PDF를 <a href="/ko/merge.html">합친</a> 뒤 표지를 맨 앞으로 옮기고 빈 페이지를 뺄 때, 세로 문서 속 가로 페이지만 돌릴 때 편해요.</p>
      <h3>화질은 그대로예요</h3>
      <p>미리보기 그림은 배치용일 뿐이에요. 저장하면 원본 페이지를 정한 순서와 회전대로 새 PDF에 복사해요. 다시 그리지 않아서 글자는 그대로 선택되고 이미지 화질도 그대로예요.</p>""",
    faq_title="PDF 페이지 순서 바꾸기",
    faq=[
        ("PDF 페이지 순서는 어떻게 바꾸나요?", "파일을 올리면 페이지가 미리보기로 나와요. 페이지를 끌어다 원하는 자리에 놓거나 ← → 버튼으로 옮긴 뒤 PDF 저장하기를 누르세요."),
        ("한 페이지만 회전할 수 있나요?", "네. 페이지 아래의 ↻ 버튼을 누르면 그 페이지만 시계 방향으로 90° 돌아가요."),
        ("페이지를 지울 수도 있나요?", "네. ✕ 버튼을 누르면 저장할 때 그 페이지가 빠져요."),
        ("휴대폰에서도 되나요?", "네. 휴대폰에서는 끌어다 놓기 대신 ← → 버튼으로 순서를 바꾸면 돼요."),
        ("파일이 서버로 올라가나요?", "아니요. 브라우저 안에서만 처리돼서 파일이 서버로 가지 않아요."),
    ],
)

KO["add-page-numbers.html"] = dict(
    title="PDF 페이지 번호 넣기 - 쪽번호 무료 추가 | SlimIO",
    desc="PDF에 페이지 번호를 넣으세요. 위치·형식·시작 번호를 고르고 표지는 건너뛸 수 있어요. 회원가입 없이 무료, 브라우저 안에서 처리돼요.",
    keywords="PDF 페이지 번호 넣기, PDF 쪽번호 넣기, PDF 페이지 번호 추가, PDF 번호 매기기, PDF 쪽번호",
    short="PDF 페이지 번호 넣기 | SlimIO",
    app_name="SlimIO PDF 페이지 번호",
    app_desc="PDF에 페이지 번호를 넣는 무료 도구. 위치·형식·시작 번호를 고르고 표지를 건너뛸 수 있어요. 브라우저에서 처리돼요.",
    features=["PDF 페이지 번호 넣기", "위치 · 형식 선택", "표지 건너뛰기", "브라우저에서 처리 (업로드 없음)"],
    h1="PDF 페이지 번호,<br /><b>한 번에 넣기.</b>",
    lead="위치와 형식만 고르면 모든 페이지에 번호가 들어가요. 무료로, 설치 없이 브라우저에서 바로.",
    ui=[
        ('<a href="/add-page-numbers.html">Page Numbers</a>', '<a href="/add-page-numbers.html">페이지 번호</a>'),
        ("File never leaves your device — numbering happens locally in your browser.", LOCAL_ONLY.format("번호를 넣어요")),
        ("<label>Position</label>", "<label>위치</label>"),
        (">Bottom center<", ">아래 가운데<"), (">Bottom right<", ">아래 오른쪽<"), (">Bottom left<", ">아래 왼쪽<"),
        (">Top center<", ">위 가운데<"), (">Top right<", ">위 오른쪽<"), (">Top left<", ">위 왼쪽<"),
        ("<label>Format</label>", "<label>형식</label>"),
        ("<label>Font size</label>", "<label>글자 크기</label>"),
        (">Small (9pt)<", ">작게 (9pt)<"), (">Medium (11pt)<", ">보통 (11pt)<"), (">Large (14pt)<", ">크게 (14pt)<"),
        ("<label>Skip first pages</label>", "<label>앞 페이지 건너뛰기</label>"),
        (">None — number every page<", ">건너뛰지 않음 — 모든 페이지에 번호<"),
        (">Skip 1 (cover page)<", ">1페이지 건너뛰기 (표지)<"),
        (">Skip 2<", ">2페이지 건너뛰기<"), (">Skip 3<", ">3페이지 건너뛰기<"),
        ("Skipped pages stay unnumbered.", "건너뛴 페이지에는 번호가 들어가지 않아요."),
        ("<label>Start at</label>", "<label>시작 번호</label>"),
        ("The number shown on the first numbered page.", "번호가 들어가는 첫 페이지에 표시될 숫자예요."),
        (">Add page numbers</button>", ">페이지 번호 넣기</button>"),
        ("<span>Numbered</span>", "<span>번호를 넣은 페이지</span>"),
    ],
    content="""
      <h2>PDF에 페이지 번호 넣는 방법</h2>
      <ul>
          <li><b>1. PDF 올리기.</b> 번호를 넣을 파일을 끌어다 놓거나 클릭해서 선택하세요.</li>
          <li><b>2. 모양 고르기.</b> 위치(위·아래, 왼쪽·가운데·오른쪽), 형식, 글자 크기를 고르세요.</li>
          <li><b>3. 다운로드.</b> 페이지 번호 넣기를 누르고 번호가 들어간 PDF를 받으세요.</li>
      </ul>
      <h3>표지는 번호 없이</h3>
      <p>보고서나 논문은 보통 표지에 번호를 넣지 않아요. <b>앞 페이지 건너뛰기</b>를 “1페이지”로 두면 둘째 페이지부터 번호가 들어가요. 시작 번호도 바꿀 수 있어요.</p>
      <h3>직접 해 봤어요: 번호를 넣으면 얼마나 커질까</h3>
      <p>2026년 12월 10일, 맥북 프로(M4 Pro)의 크롬에서 시험용 예시 파일 두 개에 번호를 넣어 봤어요. 크롬에서 PDF로 저장한 10쪽짜리 한글 보고서(263.2KB)와, 휴대폰 스캔처럼 A4 300dpi 사진 4장으로 만든 PDF(3.86MB)예요.</p>
      <div class="table-wrap"><table>
          <tr><th>파일 · 설정</th><th>결과 크기</th><th>번호가 더한 크기</th></tr>
          <tr><td>보고서, 기본값 (아래 가운데 · 1 · 11pt)</td><td>184.8KB</td><td>약 2.1KB</td></tr>
          <tr><td>보고서, ‘Page 1 of 10’ 형식 · 표지 건너뛰기</td><td>184.7KB</td><td>약 2.0KB</td></tr>
          <tr><td>스캔 4쪽, 기본값</td><td>3.86MB</td><td>약 1.0KB</td></tr>
      </table></div>
      <p>번호는 숫자와 영어로만 들어가서 한글 글꼴을 따로 넣지 않아요. 그래서 더해지는 크기가 몇 KB에 그쳤어요. 번호도 글자로 들어가서, 표지를 건너뛴 파일에서는 ‘Page 1 of 9’부터 ‘Page 9 of 9’까지 검색됐고 원래 한글 문장도 그대로 검색됐어요. 보고서 전체가 263.2KB보다 작아진 건 번호를 넣은 파일을 새로 저장하면서 PDF 안의 구조 정보가 압축됐기 때문이에요. 번호 없이 새로 저장만 해도 182.7KB라서, 그 차이를 번호가 더한 크기로 적었어요. 10쪽에 번호를 넣는 데 0.15초 걸렸어요.</p>
      <h3>함께 쓰면 좋은 도구</h3>
      <p>번호를 넣기 전에 순서부터 정리하려면 <a href="/ko/organize.html">페이지 순서 변경</a>을, 여러 파일을 먼저 하나로 묶으려면 <a href="/ko/merge.html">PDF 합치기</a>를 쓰세요. 검토용 사본이라면 <a href="/ko/watermark.html">워터마크</a>도 함께 넣을 수 있어요.</p>
      <h3>자주 쓰는 설정</h3>
      <ul>
          <li><b>표지가 있는 보고서·논문:</b> 앞 페이지 건너뛰기 → "1페이지 건너뛰기 (표지)", 시작 번호 1, 위치 아래 가운데 — 표지 다음 장이 1쪽이 돼요.</li>
          <li><b>제출 서류 묶음:</b> 위치 아래 오른쪽, 형식 "Page 1 of 10" — 빠진 페이지가 없다는 걸 한눈에 보여 줘요.</li>
          <li><b>양면 인쇄:</b> 아래 가운데가 왼쪽·오른쪽 페이지 모두에 어울려요.</li>
      </ul>
      <p>번호는 각 페이지 위에 작은 회색 글자로 더해지고, 나머지는 그대로예요. 페이지를 다시 그리지 않아서 원래 글자도 그대로 선택되고 용량도 거의 늘지 않아요.</p>""",
    faq_title="PDF 페이지 번호 넣기",
    faq=[
        ("PDF에 페이지 번호를 무료로 넣을 수 있나요?", "네. 회원가입 없이 하루 20회까지 무료로 쓸 수 있고, 결과 파일에 워터마크도 붙지 않아요."),
        ("표지에는 번호를 안 넣을 수 있나요?", "네. ‘앞 페이지 건너뛰기’에서 1페이지를 고르면 표지는 비우고 둘째 페이지부터 번호가 들어가요."),
        ("번호 형식은 어떤 게 있나요?", "1, Page 1, 1 / 10, Page 1 of 10 네 가지 중에서 고를 수 있어요."),
        ("가로 페이지나 회전된 페이지에도 제대로 들어가나요?", "네. 화면에 보이는 방향을 기준으로 위치를 잡기 때문에 가로 페이지에도 바른 방향으로 들어가요."),
        ("파일이 서버로 올라가나요?", "아니요. 브라우저 안에서만 처리돼서 파일이 서버로 가지 않아요."),
    ],
)

KO["watermark.html"] = dict(
    title="PDF 워터마크 넣기 - 대외비·사본 문구 무료 | SlimIO",
    desc="PDF 모든 페이지에 ‘대외비’, ‘사본’ 같은 워터마크를 넣으세요. 한글도 돼요. 회원가입 없이 무료이고, 파일은 브라우저 안에서만 처리돼요.",
    keywords="PDF 워터마크 넣기, PDF 워터마크, PDF 대외비 표시, PDF 사본 표시, PDF 문구 넣기, PDF 한글 워터마크",
    short="PDF 워터마크 넣기 | SlimIO",
    app_name="SlimIO PDF 워터마크",
    app_desc="PDF 모든 페이지에 문구 워터마크를 넣는 무료 도구. 한글 문구도 되고, 브라우저에서 처리돼 파일이 업로드되지 않아요.",
    features=["PDF 워터마크 넣기", "한글 문구 지원", "대각선 · 가운데 · 반복 배치", "브라우저에서 처리 (업로드 없음)"],
    h1="PDF 워터마크,<br /><b>한 번에 넣기.</b>",
    lead="‘대외비’, ‘사본’, 회사 이름까지. 모든 페이지에 한 번에 넣어요. 무료로, 설치 없이 브라우저에서 바로.",
    ui=[
        ('<a href="/watermark.html">Watermark</a>', '<a href="/watermark.html">워터마크</a>'),
        ("File never leaves your device — the watermark is added locally in your browser.", LOCAL_ONLY.format("워터마크를 넣어요")),
        ("<label>Watermark text</label>", "<label>워터마크 문구</label>"),
        ('value="CONFIDENTIAL"', 'value="대외비"'),
        ("Any language works — English, Korean, Japanese and more.", "한글, 영문, 일본어 등 어떤 언어든 돼요."),
        ("<label>Style</label>", "<label>배치</label>"),
        (">Diagonal, centered<", ">대각선 · 가운데<"), (">Horizontal, centered<", ">가로 · 가운데<"),
        (">Tiled across the page<", ">페이지 전체에 반복<"),
        ("<label>Color</label>", "<label>색상</label>"),
        (">Gray<", ">회색<"), (">Red<", ">빨간색<"), (">Blue<", ">파란색<"),
        ('<label>Opacity <span id="opv">', '<label>진하기 <span id="opv">'),
        (">Add watermark</button>", ">워터마크 넣기</button>"),
        ("<span>Watermark</span>", "<span>워터마크</span>"),
    ],
    content="""
      <h2>PDF에 워터마크 넣는 방법</h2>
      <ul>
          <li><b>1. PDF 올리기.</b> 워터마크를 넣을 파일을 끌어다 놓거나 클릭해서 선택하세요.</li>
          <li><b>2. 문구와 모양 정하기.</b> 문구를 적고 배치(대각선·가운데·반복), 색상, 진하기를 고르세요.</li>
          <li><b>3. 다운로드.</b> 모든 페이지에 워터마크가 들어간 PDF를 받으세요.</li>
      </ul>
      <h3>대외비 · 사본 · 초안 표시</h3>
      <p>외부로 나가면 안 되는 문서, 검토용 초안, 제출용 사본에 워터마크를 넣으면 용도를 분명히 보여 줄 수 있어요. 신분증이나 통장 사본에 “OO 제출용”처럼 적어 두면 다른 곳에 도용되는 걸 막는 데도 도움이 돼요.</p>
      <h3>직접 해 봤어요: 워터마크가 더하는 크기</h3>
      <p>2026년 12월 10일, 맥북 프로(M4 Pro)의 크롬에서 시험용 예시 파일 두 개에 워터마크를 넣어 봤어요. 크롬에서 PDF로 저장한 10쪽짜리 한글 보고서(263.2KB)와, 휴대폰 스캔처럼 A4 300dpi 사진 4장으로 만든 PDF(3.86MB)예요.</p>
      <div class="table-wrap"><table>
          <tr><th>파일 · 문구 · 배치</th><th>더해진 크기</th></tr>
          <tr><td>보고서 10쪽, ‘대외비’ 대각선 (기본값)</td><td>약 8.8KB</td></tr>
          <tr><td>보고서 10쪽, ‘예시은행 제출용 2026.12.10’ 반복</td><td>약 29.2KB</td></tr>
          <tr><td>보고서 10쪽, ‘COPY’ 대각선</td><td>약 2.8KB</td></tr>
          <tr><td>스캔 4쪽, ‘대외비’ 대각선</td><td>약 7.3KB</td></tr>
      </table></div>
      <p>한글 문구는 이미지 한 장으로 만들어 모든 쪽에 같이 써요. 그래서 10쪽(약 8.8KB)과 4쪽(약 7.3KB)에 넣은 크기가 비슷했어요. 영어 문구는 글자로 들어가서 더 작고 검색도 되지만, 한글 문구는 그림이라 검색되지 않아요. 워터마크를 넣은 뒤에도 원래 한글 문장은 그대로 검색됐고, 10쪽에 넣는 데 0.2초쯤 걸렸어요. 더해진 크기는 워터마크 없이 새로 저장한 파일과 비교한 값이에요. 크롬에서 만든 보고서는 새로 저장하면 PDF 안의 구조 정보가 압축돼 182.7KB가 되기 때문에, 워터마크를 넣은 결과도 원본보다 작았어요.</p>
      <h3>한글 워터마크도 돼요</h3>
      <p>영문은 선명한 글자로, 한글이나 일본어처럼 다른 문자는 고해상도 이미지로 찍혀요. 기기에서 표시할 수 있는 글자라면 모두 쓸 수 있어요. 검토용 사본에는 <a href="/ko/add-page-numbers.html">페이지 번호</a>도 함께 넣어 보세요.</p>
      <h3>스타일 고르는 법</h3>
      <p><b>대각선</b>은 '대외비', '초안'처럼 가장 흔한 모양이고 잘라 내기 어려워요. <b>가로 가운데</b>는 차분하고 읽기 쉬워서 '사본'이나 회사 이름에 어울려요. <b>바둑판</b>은 페이지 전체에 반복돼서 지우기가 가장 어려워요. 투명도는 20~30% 정도로 낮게 두어야 아래 문서가 잘 읽혀요.</p>
      <h3>신분증 사본에 워터마크 넣기</h3>
      <p>신분증이나 여권 사본을 보내야 할 때 "○○ 제출용 2026"처럼 용도를 바둑판으로 넣어 두면, 사본이 다른 곳에 쓰이기 어려워져요. 다만 워터마크는 암호화가 아니라 억제 수단이라 편집 프로그램으로 지우려는 시도는 막을 수 없어요. 사본은 믿을 수 있는 곳에만 보내세요.</p>""",
    faq_title="PDF 워터마크 넣기",
    faq=[
        ("PDF 워터마크는 무료로 넣을 수 있나요?", "네. 회원가입 없이 하루 20회까지 무료로 쓸 수 있어요."),
        ("한글 워터마크도 되나요?", "네. ‘대외비’, ‘사본’처럼 한글 문구도 그대로 넣을 수 있어요. 영문은 선명한 글자로, 한글은 고해상도 이미지로 찍혀요."),
        ("워터마크가 내용을 가리지 않나요?", "반투명하게 들어가서 내용은 그대로 읽혀요. 더 옅게 하려면 진하기를 낮추세요."),
        ("신분증 사본에 ‘제출용’ 문구를 넣어도 되나요?", "네. ‘OO 제출용’처럼 적어 두면 다른 곳에 도용되는 걸 막는 데 도움이 돼요. 파일은 브라우저 안에서만 처리돼서 서버로 가지 않아요."),
        ("넣은 워터마크를 나중에 지울 수 있나요?", "워터마크는 페이지에 합쳐져서 저장되기 때문에 이 도구로 지울 수는 없어요. 원본 파일은 따로 보관해 두세요."),
    ],
)

KO["pdf-to-jpg.html"] = dict(
    title="PDF JPG 변환 - PDF를 이미지로 무료 변환 | SlimIO",
    desc="PDF 페이지를 JPG나 PNG 이미지로 바꾸세요. 화질과 해상도를 고르면 1쪽은 이미지 한 장, 여러 쪽은 ZIP으로 한 번에 받아요. 회원가입 없이 무료, 브라우저 안에서 처리돼요.",
    keywords="PDF JPG 변환, PDF 이미지 변환, PDF를 JPG로, PDF PNG 변환, PDF 사진으로 저장",
    short="PDF JPG 변환 | SlimIO",
    app_name="SlimIO PDF JPG 변환",
    app_desc="PDF 페이지를 JPG나 PNG 이미지로 바꾸는 무료 도구. 브라우저에서 처리돼 파일이 업로드되지 않아요.",
    features=["PDF를 JPG로 변환", "PNG 무손실 저장", "화질 · 해상도 선택", "브라우저에서 처리 (업로드 없음)"],
    h1="PDF를 JPG로,<br /><b>선명하게.</b>",
    lead="모든 페이지를 이미지로 바꿔요. 1쪽이면 이미지 한 장, 여러 쪽이면 ZIP으로 한 번에 받아요. 무료로, 설치 없이 브라우저에서 바로.",
    ui=[
        ('<a href="/merge.html">Merge</a>', '<a href="/merge.html">PDF 합치기</a>'),
        ('<a href="/pdf-to-jpg.html">PDF to JPG</a>', '<a href="/pdf-to-jpg.html">PDF → JPG</a>'),
        ("File never leaves your device — conversion happens locally in your browser.", LOCAL_ONLY.format("변환해요")),
        ("Higher = sharper images but larger files.", "높을수록 선명하지만 파일이 커져요."),
        ("<label>Output</label>", "<label>저장 형식</label>"),
        (">JPG (smaller)<", ">JPG (용량 작음)<"), (">PNG (lossless)<", ">PNG (무손실)<"),
        (">Convert to JPG</button>", ">JPG로 변환하기</button>"),
        ("<span>Output</span>", "<span>저장 형식</span>"),
    ],
    content="""
      <h2>PDF를 JPG로 바꾸는 방법</h2>
      <ul>
          <li><b>1. PDF 올리기.</b> 변환할 파일을 끌어다 놓거나 클릭해서 선택하세요.</li>
          <li><b>2. 화질 고르기.</b> 화질과 해상도, 저장 형식(JPG 또는 PNG)을 고르세요.</li>
          <li><b>3. 다운로드.</b> 1쪽짜리는 이미지 한 장으로, 여러 쪽은 페이지마다 한 장씩 ZIP 파일 하나로 받아요.</li>
      </ul>
      <h3>이럴 때 쓰세요</h3>
      <p>PDF를 올릴 수 없고 이미지만 받는 곳에 제출할 때, 블로그나 SNS에 문서 일부를 올릴 때, 발표 자료에 PDF 페이지를 그림으로 넣을 때 편해요.</p>
      <h3>직접 해 봤어요: 10쪽 보고서를 이미지로</h3>
      <p>2026년 12월 10일, 맥북 프로(M4 Pro)의 크롬에서, 크롬으로 저장한 시험용 10쪽 한글 보고서(본문 10.5pt, 263.2KB)를 해상도별로 바꿔 봤어요. 화질은 기본값 85%이고, 크기는 10장의 평균이에요.</p>
      <div class="table-wrap"><table>
          <tr><th>해상도</th><th>이미지 크기 (px)</th><th>JPG 한 장</th></tr>
          <tr><td>0.5x</td><td>298×422</td><td>15.7KB</td></tr>
          <tr><td>1x</td><td>596×843</td><td>51.6KB</td></tr>
          <tr><td>1.5x (기본값)</td><td>894×1265</td><td>94.6KB</td></tr>
          <tr><td>2x</td><td>1192×1686</td><td>144.3KB</td></tr>
          <tr><td>2.5x</td><td>1490×2108</td><td>193.4KB</td></tr>
          <tr><td>3x</td><td>1788×2529</td><td>244.8KB</td></tr>
      </table></div>
      <p>0.5x는 본문 글씨를 읽을 수 없었고, 1x는 읽히지만 글씨가 작았어요. 1.5x부터 본문이 또렷했어요. 1.5x에서 화질을 30%로 내리면 한 장 47.2KB였고 글씨는 여전히 읽혔어요. 100%로 올리면 170.0KB예요. 같은 1.5x를 PNG로 저장하니 89.2KB로 JPG보다 오히려 작았어요. 흰 바탕에 글자만 있는 쪽은 PNG로도 잘 줄어들어요. 반대로 휴대폰 스캔처럼 A4 300dpi 사진 4장으로 만든 PDF는 1.5x에서 JPG가 한 장 197.3KB, PNG는 1.57MB로 8배 컸어요. 10쪽을 바꾸는 데 1.5x는 0.3초, 3x는 0.5초 걸렸어요.</p>
      <h3>JPG와 PNG 중 무엇을 고를까요?</h3>
      <p>사진이 많은 문서라면 용량이 작은 <b>JPG</b>, 글자나 도표가 많아 또렷해야 한다면 <b>PNG</b>가 좋아요. 반대로 이미지를 PDF로 묶으려면 <a href="/ko/jpg-to-pdf.html">JPG → PDF</a>를 쓰세요.</p>
      <h3>해상도 고르는 법</h3>
      <p>해상도는 페이지 한 장에 픽셀을 얼마나 쓸지 정해요. 1x는 1인치당 72픽셀이라 A4 한 장이 약 595×842픽셀, 기본값 1.5x는 약 893×1263, 2x는 약 1191×1684, 3x는 약 1786×2526픽셀이 돼요. 폰으로 보거나 온라인에 올릴 거라면 1.5x면 충분하고, 작은 글씨나 표를 확대해서 봐야 한다면 2x~3x를 고르세요.</p>
      <h3>결과물은 이렇게 나와요</h3>
      <p>페이지마다 이미지가 한 장씩, 파일 이름에 페이지 번호가 붙어서(<code>보고서_001.jpg</code>, <code>보고서_002.jpg</code> …) ZIP 하나로 내려받아져요(1쪽짜리는 이미지 한 장만). 원본 PDF는 그대로예요. 이미지가 된 글자는 복사나 검색이 안 되니, 그게 필요하면 PDF도 함께 보관하세요.</p>""",
    faq_title="PDF JPG 변환",
    faq=[
        ("PDF를 JPG로 무료 변환할 수 있나요?", "네. 회원가입 없이 하루 20회까지 무료로 쓸 수 있어요."),
        ("여러 페이지는 어떻게 받나요?", "페이지마다 이미지가 한 장씩 만들어지고, 모두 ZIP 파일 하나로 묶여서 받아요."),
        ("이미지 화질을 높일 수 있나요?", "네. 해상도를 높이면 더 선명해져요. 대신 파일이 커져요."),
        ("PNG로도 저장할 수 있나요?", "네. 저장 형식에서 PNG를 고르면 화질 손실 없이 저장돼요."),
        ("파일이 서버로 올라가나요?", "아니요. 브라우저 안에서만 처리돼서 파일이 서버로 가지 않아요."),
    ],
)

KO["jpg-to-pdf.html"] = dict(
    title="JPG PDF 변환 - 사진을 PDF로, 용량 제한(200KB·500KB)까지 무료 | SlimIO",
    desc="JPG, PNG, 휴대폰 사진 여러 장을 PDF 하나로 묶고, 200KB·500KB·1MB처럼 제출 용량 제한에 맞춰 저장하세요. 회원가입 없이 무료이고, 파일은 브라우저 안에서만 처리돼요.",
    keywords="JPG PDF 변환, 사진 PDF 변환 용량, 이미지 PDF 변환, 사진 PDF 만들기, 사진 여러장 PDF로, PDF 200KB 이하, 서류 사진 PDF 용량 줄이기",
    short="JPG PDF 변환 | SlimIO",
    app_name="SlimIO JPG PDF 변환",
    app_desc="JPG, PNG 이미지를 PDF 하나로 묶는 무료 도구. 브라우저에서 처리돼 파일이 업로드되지 않아요.",
    features=["JPG를 PDF로 변환", "여러 장을 한 파일로", "순서 변경", "PDF 용량 제한에 맞추기 (100KB~5MB, 직접 입력)", "옆으로 누운 휴대폰 사진 바로 세우기", "브라우저에서 처리 (업로드 없음)"],
    h1="사진을 PDF로,<br /><b>제출 용량까지 한 번에.</b>",
    lead="JPG, PNG, 휴대폰 사진 여러 장을 PDF 하나로 묶고, 200KB·500KB 같은 제출 용량 제한에 맞춰요. 무료로, 설치 없이 브라우저에서 바로.",
    ui=[
        ('<a href="/jpg-to-pdf.html">JPG to PDF</a>', '<a href="/jpg-to-pdf.html">JPG → PDF</a>'),
        ("Files never leave your device — conversion happens locally in your browser.", LOCAL_ONLY.format("변환해요")),
        (">Convert to PDF</button>", ">PDF로 변환하기</button>"),
        ("<span>Images</span>", "<span>이미지</span>"),
        ("<span>PDF size</span>", "<span>PDF 크기</span>"),
        ("<span>Limit</span>", "<span>제한</span>"),
        ('<label for="target">PDF size limit</label>', '<label for="target">PDF 용량 제한</label>'),
        (">No limit — keep full quality<", ">제한 없음 — 원래 화질 그대로<"),
        (">Under 100KB<", ">100KB 이하<"), (">Under 200KB<", ">200KB 이하<"), (">Under 300KB<", ">300KB 이하<"),
        (">Under 500KB<", ">500KB 이하<"), (">Under 1MB<", ">1MB 이하<"), (">Under 2MB<", ">2MB 이하<"), (">Under 4MB<", ">4MB 이하<"), (">Under 5MB<", ">5MB 이하<"),
        (">Custom limit…<", ">직접 입력…<"),
        ('<label for="kmax">Up to</label>', '<label for="kmax">최대</label>'),
        ("For upload forms with a limit: the photos are made smaller until the whole PDF fits.", "제출 용량 제한이 있을 때 고르세요. PDF 전체가 들어갈 때까지 사진을 줄여요."),
    ],
    content="""
      <h2>사진을 PDF로 바꾸는 방법</h2>
      <ul>
          <li><b>1. 이미지 올리기.</b> JPG, PNG, 아이폰 HEIC 파일을 한꺼번에 선택하거나 끌어다 놓으세요.</li>
          <li><b>2. 순서 정하기.</b> ▲ ▼ 버튼으로 순서를 바꾸고, ✕로 뺄 수 있어요.</li>
          <li><b>3. 용량 제한 고르기 (선택).</b> "PDF 200KB 이하"처럼 제출 제한이 있다면 PDF 용량 제한에서 고르세요.</li>
          <li><b>4. 다운로드.</b> 한 장이 한 페이지인 PDF를 받으세요.</li>
      </ul>
      <h3>사진 PDF를 200KB·500KB 이하로 만들기</h3>
      <p>원서 접수나 서류 제출 화면은 "PDF 1개, 최대 200KB"처럼 용량을 정해 두는 경우가 많은데, 휴대폰 사진은 한 장에 2~5MB예요. <b>PDF 용량 제한</b>에서 크기를 고르거나 <b>직접 입력</b>으로 원하는 KB를 넣으세요. 사진이 이미 제한 안에 들어가면 원래 화질 그대로 넣어요. 넘으면 사진을 JPG로 다시 저장하면서 화질을 먼저 낮추고, 그래도 크면 픽셀 크기를 줄여요. 매번 PDF 전체 용량을 확인해서 제한 안에 들어갈 때까지 반복해요. 페이지 크기는 그대로라 선명도만 달라져요.</p>
      <p>테스트해 보니 휴대폰 크기(3024×4032px, 장당 약 4MB, 카메라 노이즈 포함)로 찍은 인쇄물 사진 3장을 200KB 제한으로 넣었을 때 192KB PDF가 나왔어요. 사진은 긴 변 약 650px로 저장됐고 글자는 읽을 수 있었어요. 노이즈가 적은 서류 사진 3장(합계 11.3MB)은 같은 200KB 제한에서 긴 변 1600px로 저장돼 작은 글씨까지 읽혔어요. 결과 화면에 저장된 크기를 보여 주고, 작은 글씨가 읽기 어려울 만큼(긴 변 1000px 미만) 줄었으면 알려 줘요. 그럴 땐 제한을 높이거나, 사진 수를 줄이거나, 종이 주변 책상을 잘라 내면 좋아져요. 용량 제한별·장수별로 글씨가 어디까지 읽히는지는 <a href="/ko/guides/multiple-photos-to-pdf.html">사진 여러 장을 PDF 하나로 만들기</a>에 비교해 뒀어요.</p>
      <h3>이럴 때 쓰세요</h3>
      <p>휴대폰으로 찍은 서류 사진을 PDF 하나로 제출할 때, 영수증이나 증빙 사진을 한 파일로 정리할 때, 여러 장의 스캔 이미지를 문서로 묶을 때 편해요.</p>
      <h3>이미 만든 PDF가 너무 크다면</h3>
      <p>휴대폰 사진은 한 장에 수 MB라서 여러 장을 묶으면 금방 커져요. 다음부터는 변환할 때 용량 제한을 고르세요. 이미 만든 PDF는 <a href="/ko/">PDF 용량 줄이기</a>나 <a href="/ko/compress-pdf-to-1mb.html">1MB로 줄이기</a>로 줄일 수 있어요.</p>
      <h3>페이지는 이렇게 만들어져요</h3>
      <p>사진 한 장이 PDF 한 페이지가 되고, 페이지 크기는 사진 크기 그대로예요. 자르거나 늘리거나 여백을 넣지 않아요. 용량 제한이 없으면 JPG는 다시 압축하지 않고 그대로 넣어서 화질이 그대로고, PNG도 마찬가지예요. WebP와, 옆으로 저장된 휴대폰 사진(파일 안의 방향 정보로 세워 보이는 사진)은 고화질 JPG로 다시 그려 넣어서 모든 페이지가 바로 서요. 그래서 제한이 없으면 PDF 용량은 넣은 사진 용량의 합과 비슷해요.</p>
      <h3>폰 사진으로 서류 PDF 만들기</h3>
      <ol>
          <li>서류를 밝은 곳에서 바로 위에서 찍고, 종이가 화면을 가득 채우게 하세요.</li>
          <li>책상이 같이 찍혔다면 폰 사진 편집에서 잘라 주세요.</li>
          <li>사진을 모두 올리고 화살표로 순서를 맞춘 뒤 변환하세요.</li>
          <li>제출 용량 제한(예: 500KB, 2MB)이 있다면 변환하기 전에 PDF 용량 제한에서 고르세요. 이미 만든 PDF는 <a href="/ko/compress-pdf-to-500kb.html">PDF 용량 맞추기</a>로 줄일 수 있어요.</li>
      </ol>""",
    faq_title="JPG PDF 변환",
    faq=[
        ("사진으로 200KB 이하 PDF를 만들려면 어떻게 하나요?", "사진을 올리고 PDF 용량 제한에서 200KB 이하를 고른 뒤 PDF로 변환하기를 누르세요. PDF 전체가 200KB 아래로 들어갈 때까지 사진 화질을 낮추고, 필요하면 크기도 줄여요. 다른 용량은 직접 입력으로 넣을 수 있어요."),
        ("사진을 PDF로 무료 변환할 수 있나요?", "네. 회원가입 없이 하루 20회까지 무료로 쓸 수 있어요."),
        ("휴대폰 사진이 옆으로 누워서 들어가요.", "휴대폰은 사진을 옆으로 저장하고 어느 쪽이 위인지 파일 안에 적어 두는 경우가 많아요. SlimIO는 그 정보를 읽어서 페이지를 바로 세워요. 그래도 이상하면 사진 앱에서 회전해 다시 저장한 뒤 올려 보세요."),
        ("여러 장을 PDF 하나로 만들 수 있나요?", "네. 여러 장을 한꺼번에 올리면 올린 순서대로 한 장이 한 페이지가 돼요. ▲ ▼ 버튼으로 순서를 바꿀 수 있어요."),
        ("어떤 이미지 형식을 지원하나요?", "JPG, PNG, WebP와 아이폰 HEIC 사진이 돼요. HEIC도 브라우저 안에서 열고, 첫 장은 변환 도구를 불러오느라 몇 초 더 걸려요."),
        ("휴대폰 사진도 되나요?", "네. 아이폰, 갤럭시 브라우저에서 사진을 바로 골라 PDF로 만들 수 있어요."),
        ("파일이 서버로 올라가나요?", "아니요. 브라우저 안에서만 처리돼서 사진이 서버로 가지 않아요."),
    ],
)

KO["receipt-to-pdf.html"] = dict(
    title="영수증 스캔 PDF 만들기 - A4 용지에 여러 장 붙여 제출, 번호·용량까지 무료 | SlimIO",
    desc="영수증을 A4 용지에 붙여 스캔하지 않아도 돼요. 휴대폰으로 찍은 영수증을 A4 한 장에 2·4·6장씩 모아 PDF 하나로 만들고, 번호·표지 목록과 합계·5MB 같은 제출 용량까지 맞추세요. 회원가입 없이 무료, 브라우저 안에서만 처리돼요.",
    keywords="영수증 PDF 만들기, 영수증 스캔, 영수증 A4 용지 제출, 영수증 A4 한장에, 영수증 첨부 방법, 영수증 첨부지, 경비 정산 영수증 PDF, 영수증 사진 PDF 변환, 증빙서류 PDF 용량 줄이기, 영수증 PDF 5MB",
    short="영수증 PDF 만들기 | SlimIO",
    app_name="SlimIO 영수증 PDF 만들기",
    app_desc="영수증 사진을 A4에 모아 번호를 붙이고, 표지 목록과 합계를 넣고, 제출 용량에 맞춰 PDF 하나로 만드는 무료 도구. 브라우저에서 처리돼 영수증이 업로드되지 않아요.",
    features=["A4 한 장에 영수증 1·2·4·6장 배치", "사진에서 영수증만 잘라 똑바로 세우기", "영수증 번호 붙이기", "표지 목록과 합계 (선택)", "파일 이름·파일 날짜 순서로 정렬", "흐린 영수증 글씨 선명하게", "PDF 용량 제한에 맞추기 (1MB~20MB, 직접 입력)", "브라우저에서 처리 (업로드 없음)"],
    h1="영수증을 PDF로,<br /><b>제출용으로 보기 좋게.</b>",
    lead="영수증 사진을 A4에 2장·4장·6장씩 모으고, 번호와 표지 목록·합계를 넣고, 제출 용량 제한까지 맞춰요. 무료로, 설치 없이 브라우저에서 바로.",
    ui=[
        (">Drop receipt photos here<", ">영수증 사진을 여기에 끌어다 놓으세요<"),
        ("Receipts never leave your device — everything happens locally in your browser.", LOCAL_ONLY.format("처리해요")),
        (">Sort by file name<", ">파일 이름순 정렬<"),
        (">Sort by file date<", ">파일 날짜순 정렬<"),
        ('<label for="per">Receipts per page</label>', '<label for="per">한 페이지에 영수증</label>'),
        (">1 — one receipt per page<", ">1장 — 한 페이지에 한 장씩<"),
        (">2 per page<", ">2장씩<"), (">4 per page<", ">4장씩<"), (">6 per page<", ">6장씩<"),
        ("Pages are A4. Tall receipts are placed side by side, wide ones one above the other.", "페이지는 A4예요. 길쭉한 영수증은 옆으로 나란히, 가로로 넓은 영수증은 위아래로 놓아요."),
        (" Cut the receipt out of each photo (drops the table around it)", " 사진에서 영수증만 잘라 크게 (주변 책상 빼기)"),
        (" Number the receipts (1, 2, 3…)", " 영수증에 번호 붙이기 (1, 2, 3…)"),
        (" Make faded text clearer (black &amp; white)", " 흐린 글씨 선명하게 (흑백으로)"),
        (" Add a cover page with a list and total", " 표지에 목록과 합계 넣기"),
        ('<label for="c-title">Cover page</label>', '<label for="c-title">표지</label>'),
        ('placeholder="Title (for example: Expense receipts, October)"', 'placeholder="제목 (예: 10월 경비 영수증)"'),
        ('placeholder="Name, project or period (optional)"', 'placeholder="이름, 과제명 또는 기간 (선택)"'),
        ("Fill in the date, store and amount under each receipt above. The numbers match the numbers on the receipts.", "위 목록에서 영수증마다 날짜, 사용처, 금액을 적으세요. 표의 번호는 영수증에 붙은 번호와 같아요."),
        ('<label for="target">PDF size limit</label>', '<label for="target">PDF 용량 제한</label>'),
        (">No limit — keep full quality<", ">제한 없음 — 원래 화질 그대로<"),
        (">Under 1MB<", ">1MB 이하<"), (">Under 2MB<", ">2MB 이하<"), (">Under 5MB<", ">5MB 이하<"),
        (">Under 10MB<", ">10MB 이하<"), (">Under 20MB<", ">20MB 이하<"),
        (">Custom limit…<", ">직접 입력…<"),
        ('<label for="kmax">Up to</label>', '<label for="kmax">최대</label>'),
        ("For upload forms with a limit: the pages are made smaller until the whole PDF fits.", "제출 용량 제한이 있을 때 고르세요. PDF 전체가 들어갈 때까지 페이지를 줄여요."),
        (">Make PDF</button>", ">PDF 만들기</button>"),
        ("<span>Receipts</span>", "<span>영수증</span>"),
        ("<span>PDF size</span>", "<span>PDF 크기</span>"),
        ("<span>Limit</span>", "<span>제한</span>"),
    ],
    content="""
      <h2>영수증을 PDF 하나로 만드는 방법</h2>
      <p>경비 정산, 연구비·과제 집행, 종합소득세 신고 증빙처럼 영수증을 PDF 하나로 내라는 곳이 많고, 때로는 A4 한 장에 여러 장을 붙여서 내라고 해요. SlimIO가 페이지 배치를 대신 해 드려요. 모두 브라우저 안에서 처리돼서 영수증이 서버로 올라가지 않아요.</p>
      <ul>
          <li><b>1. 영수증 사진 올리기.</b> JPG, PNG, WebP, 아이폰 HEIC 파일을 끌어다 놓거나 클릭해서 고르세요.</li>
          <li><b>2. 순서 정하기.</b> ▲ ▼ 버튼으로 옮기거나, 파일 이름순·파일 날짜순으로 한 번에 정렬하세요.</li>
          <li><b>3. 배치 고르기.</b> 한 페이지에 1·2·4·6장, 번호, 표지, 용량 제한을 정하세요.</li>
          <li><b>4. PDF 만들기.</b> 받은 PDF를 정산 문서나 제출 화면에 올리면 돼요.</li>
      </ul>
      <h3>영수증 A4 용지 제출, 풀칠·스캔 없이</h3>
      <p>영수증을 A4 용지에 붙인 뒤 스캔해서 내라는 곳이 많아요. 영수증마다 풀칠하고 스캐너 앞에 서는 대신, 휴대폰으로 영수증을 찍어 여기서 A4에 배치하면 같은 모양의 PDF가 나와요. 한 장에 몇 장씩 붙일지, 번호를 붙일지 고를 수 있고, 첨부 파일 용량 제한이 있으면 그 안으로 맞춰요. 종이로 내야 한다면 이 PDF를 그대로 인쇄하면 돼요.</p>
      <h3>A4 한 장에 영수증 여러 장</h3>
      <p>영수증을 한 페이지에 한 장씩이 아니라 A4 한 장에 모아서 붙이는 곳이 많아요. 2장·4장·6장씩을 고르면 영수증이 가장 크게 보이는 배치를 SlimIO가 골라요. 길쭉한 영수증은 옆으로 나란히, 가로로 넓은 영수증은 위아래로 놓아요. 사진은 먼저 영수증 부분만 잘라내서 주변 책상이 자리를 차지하지 않아요. 영수증마다 얇은 테두리가 생기고, 원하면 모서리에 번호도 붙어요.</p>
      <h3>표지에 목록과 합계 넣기</h3>
      <p><b>표지에 목록과 합계 넣기</b>를 켜고 영수증마다 날짜, 사용처, 금액을 적으면 첫 페이지가 표로 만들어져요. 표의 번호는 영수증에 붙은 번호와 같고, 맨 아래에 합계가 나와요. 영수증을 자동으로 읽지는 않아요. 표에 들어갈 내용은 직접 정하니까 틀릴 일이 없어요.</p>
      <h3>5MB·10MB·20MB 이하로 만들기</h3>
      <p>휴대폰 사진은 한 장에 수 MB라서 영수증이 쌓이면 제출 용량 제한을 금방 넘어요. <b>PDF 용량 제한</b>에서 크기를 고르거나 <b>직접 입력</b>으로 원하는 KB를 넣으세요. 페이지를 JPG로 다시 저장하면서 화질을 먼저 낮추고, 그래도 크면 크기를 줄여서 PDF 전체가 들어가게 해요. 결과 화면에 어떻게 줄였는지 알려 주고, 그래도 안 들어가면 만들 수 있는 가장 작은 파일을 주면서 그렇다고 알려 줘요.</p>
      <h3>흐린 영수증 글씨 선명하게</h3>
      <p>감열지 영수증은 시간이 지나면 연한 회색으로 날아가요. <b>흐린 글씨 선명하게</b>를 켜면 영수증을 흑백으로 바꾸고 밝기 범위를 늘려서 글씨는 진하게, 종이는 하얗게 만들어요. 영수증을 평평하게 놓고 바로 위에서, 그림자와 손가락이 안 나오게 밝은 곳에서 찍으면 가장 잘 나와요.</p>
      <h3>이럴 때 팁</h3>
      <ul>
          <li>영수증은 어두운 책상이나 바닥 위에서 찍으세요. 사진마다 영수증만 자동으로 잘라내요. 흰 책상 위라면 종이와 책상을 구분하지 못하니 폰 사진 편집에서 잘라서 올리세요. 영수증이 사진을 가득 채울수록 PDF에서 더 크게 보여요.</li>
          <li>사진 이름을 01, 02, 03처럼 붙이고 <b>파일 이름순 정렬</b>을 누르면 순서를 한 번에 맞출 수 있어요.</li>
          <li>컴퓨터로 옮긴 아이폰 HEIC 사진도 JPG로 바꾸지 않고 그대로 올리면 돼요.</li>
          <li>이미 만든 PDF를 합치려면 <a href="/ko/merge.html">PDF 합치기</a>를, 용량이 큰 PDF는 <a href="/ko/">PDF 용량 줄이기</a>를 쓰세요.</li>
      </ul>""",
    faq_title="영수증 PDF 만들기",
    faq=[
        ("영수증을 A4 한 장에 여러 장 넣으려면 어떻게 하나요?", "영수증 사진을 올리고 한 페이지에 2장·4장·6장 중 하나를 고른 뒤 PDF 만들기를 누르세요. 영수증이 가장 크게 보이도록 길쭉한 영수증은 옆으로 나란히, 넓은 영수증은 위아래로 배치해요."),
        ("표지에 목록과 합계를 넣을 수 있나요?", "네. 표지에 목록과 합계 넣기를 켜고 영수증마다 날짜, 사용처, 금액을 적으면 첫 페이지에 번호가 붙은 표와 합계가 들어가요. 표의 번호는 영수증에 붙은 번호와 같아요."),
        ("PDF를 5MB나 10MB 이하로 만들려면 어떻게 하나요?", "PDF 만들기를 누르기 전에 PDF 용량 제한에서 크기를 고르세요. PDF 전체가 들어갈 때까지 페이지 화질을 낮추고, 필요하면 크기도 줄여요. 다른 용량은 직접 입력으로 넣을 수 있어요."),
        ("영수증 글씨가 흐려요. 선명하게 할 수 있나요?", "흐린 글씨 선명하게를 켜세요. 영수증을 흑백으로 바꾸고 밝기 범위를 늘려서 연한 회색 글씨를 진하게 만들어요. 바로 위에서 밝은 곳에서 찍은 사진일수록 잘 나와요."),
        ("스캐너 없이 영수증을 스캔한 것처럼 만들 수 있나요?", "네. 영수증을 평평하게 놓고 휴대폰으로 바로 위에서 찍은 뒤 흐린 글씨 선명하게를 켜면 흑백 스캔본처럼 나와요. 여러 장을 A4에 모아 PDF 하나로 받으면 돼요."),
        ("사진에 찍힌 책상은 잘라낼 수 있나요?", "네. '사진에서 영수증만 잘라 크게'가 기본으로 켜져 있어요. 어두운 책상 위의 밝은 종이를 찾아서, 살짝 기울어진 영수증은 똑바로 세우고 나머지를 잘라내요. 그래서 영수증이 더 크게 들어가요. 흰 책상 위에서는 종이와 책상을 구분하지 못해 사진을 그대로 써요. 어두운 곳에 놓고 찍거나 미리 잘라서 올리세요."),
        ("영수증 순서는 어떻게 정해지나요?", "목록 순서대로예요. ▲ ▼ 버튼으로 하나씩 옮기거나, 파일 이름순 정렬·파일 날짜순 정렬로 한꺼번에 맞출 수 있어요."),
        ("어떤 이미지 형식을 지원하나요?", "JPG, PNG, WebP와 아이폰 HEIC 사진이 돼요. HEIC도 브라우저 안에서 열고, 첫 장은 변환 도구를 불러오느라 몇 초 더 걸려요."),
        ("영수증이 서버로 올라가나요?", "아니요. 브라우저 안에서만 처리돼서 영수증이 서버로 가지 않아요."),
    ],
)

KO["compress-image.html"] = dict(
    title="사진 용량 줄이기 - 이미지 용량·크기 줄이기 무료 | SlimIO",
    desc="사진·이미지 용량을 100KB, 200KB처럼 원하는 크기로 줄이세요. 증명사진 규격 맞추기와 위치정보 삭제까지. 회원가입 없이 무료, 브라우저에서 처리돼요.",
    keywords="사진 용량 줄이기, 이미지 용량 줄이기, 사진 크기 줄이기, 증명사진 용량 줄이기, 사진 100KB 줄이기, JPG 용량 줄이기, 이미지 압축",
    short="사진 용량 줄이기 | SlimIO",
    app_name="SlimIO 사진 용량 줄이기",
    app_desc="사진과 이미지 용량을 원하는 KB로 줄이는 무료 도구. 증명사진 규격 맞추기와 위치정보 삭제도 돼요. 브라우저에서 처리돼 사진이 업로드되지 않아요.",
    features=["사진 용량 줄이기 (JPG · PNG · WebP)", "원하는 KB로 맞추기", "증명사진 · 여권사진 규격", "위치정보(EXIF) 삭제", "브라우저에서 처리 (업로드 없음)"],
    h1="사진 용량 줄이기,<br /><b>화질은 그대로.</b>",
    lead="JPG·PNG 사진을 100KB, 200KB처럼 원하는 용량으로. 여러 장도 한 번에, 무료로, 설치 없이.",
    ui=[
        (">Drop images here<", ">사진을 여기에 끌어다 놓으세요<"),
        ("Images never leave your device. Location data (EXIF) is removed.", "사진은 내 기기 밖으로 나가지 않아요. 위치정보(EXIF)도 지워져요."),
        ("<label>Target size</label>", "<label>목표 용량</label>"),
        (">No limit — just optimize<", ">제한 없음 — 알맞게 최적화<"),
        ("Each image gets the best quality that still fits.", "사진마다 그 용량 안에서 가장 좋은 화질로 맞춰요."),
        ("<label>Resize</label>", "<label>크기 조절</label>"),
        (">Keep original dimensions<", ">원래 크기 유지<"),
        (">Longest side 1920px<", ">긴 변 1920px<"), (">Longest side 1280px<", ">긴 변 1280px<"), (">Longest side 800px<", ">긴 변 800px<"),
        (">ID photo 3×4 cm (354×472px)<", ">증명사진 3×4cm (354×472px)<"),
        (">Passport photo 3.5×4.5 cm (413×531px)<", ">여권사진 3.5×4.5cm (413×531px)<"),
        (">US visa 600×600 px (square)<", ">미국 비자 600×600px (정사각형)<"),
        (">China visa photo 354×472 px (40–120KB)<", ">중국 비자 354×472px (40~120KB)<"),
        (">UK ETA photo 600×750 px (50KB+)<", ">영국 ETA 600×750px (50KB 이상)<"),
        (">Pakistan passport (online) 35×45 mm, 413×531 px (≤20KB)<", ">파키스탄 여권(온라인) 35×45mm, 413×531px (20KB 이하)<"),
        (">India OCI photo 600×600 px (≤200KB)<", ">인도 OCI 사진 600×600px (200KB 이하)<"),
        (">Bank exam photo 200×230 px (IBPS / SBI)<", ">인도 은행 시험 사진 200×230px (IBPS / SBI)<"),
        (">Korea Q-Net exam photo 300×400 px<", ">큐넷 자격시험 300×400px<"),
        (">Korea civil service exam 137×177 px<", ">공무원 시험 원서 137×177px<"),
        (">Korean History Exam 120×160 px<", ">한국사능력검정 120×160px<"),
        (">Korea KCCI license exams 400×500 px (≤50KB)<", ">대한상의 컴활·워드 400×500px (50KB 이하)<"),
        (">Korea KPC exams (ITQ) 225×300 px<", ">KPC ITQ·GTQ 225×300px<"),
        (">Korea TOEIC photo 300×400 px<", ">토익·토익스피킹 300×400px<"),
        (">Korea TEPS photo 126×165 px (≤50KB)<", ">텝스 126×165px (50KB 이하)<"),
        (">Korea health licensing exams (KUKSIWON) 413×531 px<", ">국시원 간호사·요양보호사 등 413×531px<"),
        (">Korea driver's licence (online) 413×531 px (≤500KB)<", ">운전면허 갱신·재발급(온라인) 413×531px (500KB 이하)<"),
        (">Korea passport re-issue (Gov24) 413×531 px (≤500KB)<", ">여권 재발급(정부24) 413×531px (500KB 이하)<"),
        (">Korea resident ID card (Gov24) 413×531 px<", ">주민등록증(정부24) 413×531px<"),
        (">India e-Visa photo 600×600 px (≤1MB)<", ">인도 e-비자 600×600px (1MB 이하)<"),
        (">Korea alien registration card (ARC) 413×531 px (≤95KB)<", ">외국인등록증 3.5×4.5cm 413×531px (95KB 이하)<"),
        (">HSK photo (HSK Korea office) 115×150 px (50–500KB)<", ">HSK 한국사무국 115×150px (50~500KB)<"),
        (">HSK photo (HSK test centre, Korea) 177×236 px (50KB–1MB)<", ">HSK 시험센터 177×236px (50KB~1MB)<"),
        (">JLPT photo (Yeongnam, bsjlpt.or.kr) 360×480 px (30–200KB)<", ">JLPT 영남(부산실시위원회) 360×480px (30~200KB)<"),
        (">Vietnam e-Visa photo 4×6 cm, 472×709 px (≤2MB)<", ">베트남 e-비자 4×6cm 472×709px (2MB 미만)<"),
        (">JobKorea résumé photo 103×132 px<", ">잡코리아 이력서 103×132px<"),
        (">Saramin résumé photo 100×140 px<", ">사람인 이력서 100×140px<"),
        (">UPSC photo 450×600 px (20–200KB)<", ">인도 UPSC 사진 450×600px (20~200KB)<"),
        ("📋 Paste your form's photo requirements <small>(optional)</small>", "📋 원서의 사진 규격 붙여넣기 <small>(선택)</small>"),
        ('placeholder="e.g. Photo 200 x 230 pixels, file size 20 KB to 50 KB, JPG"', 'placeholder="예: 사진 3x4cm, 200 x 230 픽셀, 20KB~50KB, JPG"'),
        ('<option value="custom">Custom range…</option>', '<option value="custom">직접 입력…</option>'),
        ('<label for="kmin">From</label>', '<label for="kmin">최소</label>'), ('<label for="kmax">to</label>', '<label for="kmax">최대</label>'),
        ('<option value="20-50KB">20–50KB</option>', '<option value="20-50KB">20~50KB</option>'),
        (">Custom size in pixels…<", ">픽셀 직접 입력…<"),
        ('<label for="cw">Width</label>', '<label for="cw">가로</label>'), ('<label for="ch">Height</label>', '<label for="ch">세로</label>'),
        ("ID, passport and custom sizes are cropped to the right shape — you can move the frame.", "증명·여권사진과 직접 입력한 크기는 비율에 맞게 잘라요. 자르는 위치는 옮길 수 있어요."),
        ('aria-label="Crop preview"', 'aria-label="자르기 미리보기"'),
        ('<label for="zoom">Zoom</label>', '<label for="zoom">확대</label>'),
        ('id="cropreset">Reset</button>', 'id="cropreset">처음으로</button>'),
        ("Drag the frame so your face sits inside the guide.</div>", "틀을 끌어서 얼굴이 점선 안에 들어오게 하세요.</div>"),
        ("<label>Format</label>", "<label>저장 형식</label>"),
        (">JPG — works everywhere<", ">JPG — 어디서나 호환<"),
        (">WebP — smaller, keeps transparency<", ">WebP — 더 작고 투명 배경 유지<"),
        (">PNG — lossless, larger<", ">PNG — 무손실, 용량 큼<"),
        (">Compress images</button>", ">사진 용량 줄이기</button>"),
        ("↓ Download all (ZIP)", "↓ 전체 다운로드 (ZIP)"),
    ],
    content="""
      <h2>사진 용량 줄이는 방법</h2>
      <ul>
          <li><b>1. 사진 올리기.</b> JPG, PNG, WebP 사진을 한 장이든 여러 장이든 끌어다 놓으세요.</li>
          <li><b>2. 용량 고르기.</b> “200KB 이하”처럼 목표 용량을 고르고, 필요하면 크기도 조절하세요. “제한 없음”으로 두면 알맞게 최적화만 해요.</li>
          <li><b>3. 다운로드.</b> 한 장씩 받거나, 전체를 ZIP 하나로 받으세요.</li>
      </ul>
      <h3>업로드 용량 제한에 걸렸다면</h3>
      <p>채용 사이트, 학교 시스템, 관공서 민원 신청에서는 사진을 100KB나 200KB 이하로 제한하는 경우가 많아요. 그 용량을 고르면 먼저 화질을 조절하고, 그래도 크면 크기를 조금씩 줄여서 제한 안에서 가장 선명한 사진을 만들어요.</p>
      <h3>증명사진 · 여권사진 규격</h3>
      <p>“증명사진 3×4cm”, “여권사진 3.5×4.5cm”를 고르면 규격 비율에 맞게 자르고, 온라인 접수에서 흔히 요구하는 픽셀 크기로 맞춰요. 사진 위에 나오는 틀을 얼굴로 옮기고 확대하면 원하는 부분만 남길 수 있어요. 자세한 방법은 <a href="/ko/compress-id-photo.html">증명사진 용량 줄이기</a>에서 볼 수 있어요.</p>
      <h3>위치정보도 함께 지워요</h3>
      <p>모든 처리는 브라우저 안에서 이루어져서 사진이 서버로 올라가지 않아요. 다시 저장하는 과정에서 사진에 숨어 있는 촬영 위치(GPS), 기종, 촬영 날짜 같은 정보(EXIF)도 지워져요. 사진을 문서로 묶어야 한다면 <a href="/ko/jpg-to-pdf.html">JPG → PDF</a>로 만든 뒤 <a href="/ko/">PDF 용량 줄이기</a>를 쓰세요.</p>""",
    faq_title="사진 용량 줄이기",
    faq=[
        ("사진 용량을 무료로 줄이려면 어떻게 하나요?", "이 페이지에 사진을 올리고 “200KB 이하”처럼 목표 용량을 고른 뒤 사진 용량 줄이기를 누르세요. 사진마다 그 용량 안에서 가장 좋은 화질로 만들어 주고, 한 장씩 또는 ZIP으로 받을 수 있어요."),
        ("사진이 서버로 올라가나요?", "아니요. 모든 처리가 브라우저 안에서 이루어져서 사진이 내 기기 밖으로 나가지 않아요."),
        ("사진의 위치정보도 지워지나요?", "네. 사진을 다시 저장하면서 촬영 위치(GPS), 기종, 촬영 날짜 같은 EXIF 정보가 지워져요."),
        ("증명사진 규격에 맞출 수 있나요?", "네. 증명사진 3×4cm나 여권사진 3.5×4.5cm를 고르면 비율에 맞게 자르고(틀을 끌어서 위치 조정 가능), 접수 사이트에서 흔히 요구하는 픽셀 크기로 맞춰요."),
        ("아이폰 HEIC 사진도 되나요?", "네. HEIC 사진도 그대로 올리면 브라우저 안에서 열어서 JPG로 저장해요. 첫 장은 변환 도구를 불러오느라 몇 초 더 걸려요. 용량은 그대로 두고 JPG로만 바꾸려면 HEIC → JPG 도구를 쓰세요."),
    ],
)

KO["heic-to-jpg.html"] = dict(
    title="HEIC JPG 변환 - 아이폰 사진 무료 변환, 여러 장 한 번에 | SlimIO",
    desc="아이폰 HEIC 사진을 JPG로 무료 변환하세요. 여러 장을 한 번에 바꿔 ZIP으로 받고, 1MB·500KB 같은 용량 제한도 맞춰요. 프로그램 설치·회원가입 없이 브라우저 안에서만 처리돼서 사진이 업로드되지 않아요.",
    keywords="HEIC JPG 변환, 아이폰 HEIC JPG 변환, HEIC JPG 변환 무료, HEIC JPG 변환 사이트, HEIC JPG 변환 프로그램, HEIC 변환, HEIC 파일 열기, 아이폰 사진 JPG 변환, HEIF JPG 변환",
    short="HEIC JPG 변환 | SlimIO",
    app_name="SlimIO HEIC JPG 변환",
    app_desc="아이폰 HEIC·HEIF 사진을 JPG로 바꾸는 무료 도구. 여러 장을 한 번에 바꾸고 용량 제한도 맞춰요. 브라우저에서 처리돼 사진이 업로드되지 않아요.",
    features=["HEIC·HEIF를 JPG로 변환", "여러 장 한 번에, ZIP으로 받기", "화질 선택", "용량 제한 맞추기 (100KB~2MB)", "브라우저에서 처리 (업로드 없음)", "회원가입 없음"],
    h1="HEIC를 JPG로,<br /><b>설치 없이 무료로.</b>",
    lead="아이폰 HEIC 사진을 어디에나 올릴 수 있는 JPG로 바꿔요. 한 장도, 여러 장도 한 번에. 사진은 업로드되지 않아요.",
    ui=[
        (">Drop HEIC photos here<", ">HEIC 사진을 여기에 끌어다 놓으세요<"),
        ("Photos never leave your device — they are converted right in your browser.", LOCAL_ONLY.format("JPG로 바꿔요")),
        ('<label for="quality">JPG quality</label>', '<label for="quality">JPG 화질</label>'),
        (">High — 92% (looks the same)<", ">높게 — 92% (눈으로 보기엔 그대로)<"),
        (">Standard — 85%<", ">보통 — 85%<"),
        (">Smaller — 75%<", ">작게 — 75%<"),
        ('<label for="resize">Picture size</label>', '<label for="resize">사진 크기</label>'),
        (">Keep the original size<", ">원래 크기 그대로<"),
        (">Longest side 2048px<", ">긴 쪽 2048px<"), (">Longest side 1600px<", ">긴 쪽 1600px<"), (">Longest side 1280px<", ">긴 쪽 1280px<"),
        ('<label for="target">Keep under</label>', '<label for="target">용량 제한</label>'),
        (">No size limit<", ">제한 없음<"),
        (">Under 2MB<", ">2MB 이하<"), (">Under 1MB<", ">1MB 이하<"), (">Under 500KB<", ">500KB 이하<"),
        (">Under 200KB<", ">200KB 이하<"), (">Under 100KB<", ">100KB 이하<"),
        ('For an exact range like 20–50KB or an ID photo size, use <a href="/compress-image.html">Compress Image</a> or <a href="/compress-id-photo.html">ID Photo</a> — they open HEIC too.',
         '20~50KB 같은 정확한 범위나 증명사진 규격이 필요하면 <a href="/compress-image.html">사진 용량 줄이기</a>나 <a href="/compress-id-photo.html">증명사진</a>을 쓰세요. 두 도구도 HEIC를 그대로 열어요.'),
        (">Convert to JPG</button>", ">JPG로 변환하기</button>"),
        ("↓ Download all (ZIP)", "↓ 전체 다운로드 (ZIP)"),
    ],
    content="""
      <h2>HEIC를 JPG로 바꾸는 방법</h2>
      <ul>
          <li><b>1. 사진 올리기.</b> HEIC·HEIF 파일을 끌어다 놓거나 클릭해서 고르세요. 여러 장을 한꺼번에 올려도 돼요.</li>
          <li><b>2. 화질 고르기.</b> '높게'면 눈으로 보기엔 원본과 같아요. 제출처에 용량 제한이 있을 때만 용량 제한을 고르세요.</li>
          <li><b>3. 바꾸고 받기.</b> 사진마다 같은 이름의 JPG가 생겨요. 여러 장은 ZIP 하나로 받을 수 있어요.</li>
      </ul>
      <h3>아이폰 사진이 HEIC인 이유</h3>
      <p>아이폰은 iOS 11부터 카메라 포맷이 '고효율'로 되어 있으면 사진을 HEIC로 저장해요. 처음 설정이 고효율이라 대부분의 아이폰 사진이 HEIC예요. 같은 화질의 JPG보다 용량이 절반쯤이라 폰 저장 공간은 아껴 주지만, 아직 JPG만 받는 곳이 많아요. 원서 접수, 토익 사진 등록, 정부24, 사람인 같은 채용 사이트, 예전 버전 윈도우가 그래요. 파일을 거절하거나 "지원하지 않는 형식"이라고 나와요.</p>
      <h3>이럴 때 JPG로 바꾸세요</h3>
      <ul>
          <li><b>"JPG, JPEG, PNG만 가능"이라고 적힌 업로드 화면.</b> 먼저 JPG로 바꾼 뒤 올리세요.</li>
          <li><b>컴퓨터로 옮긴 아이폰 사진.</b> AirDrop, USB 케이블, 아이클라우드로 옮기면 원본 .HEIC 파일이 그대로 오는 경우가 많고, 윈도우는 따로 확장 프로그램을 깔아야 열려요.</li>
          <li><b>HEIC를 못 여는 사람에게 보낼 때.</b> 상대 폰이나 프로그램이 HEIC를 못 열면 JPG로 보내세요.</li>
      </ul>
      <h3>화질과 용량, 빠지는 정보</h3>
      <p>'높게(92%)'로 바꾼 JPG는 원본과 똑같아 보여요. HEIC가 압축을 더 잘해서 JPG가 HEIC보다 조금 커지는 게 보통이에요. 메일이나 메신저로 보낼 거라면 '보통(85%)'이나 '작게(75%)'가 가벼워요. 제출처가 1MB나 500KB 같은 제한을 두면 <b>용량 제한</b>에서 고르세요. 필요한 만큼만 화질을 낮추고, 화질 50%로도 넘을 때만 사진 크기를 줄여요. 촬영 위치 같은 카메라 정보는 JPG에 옮겨 담지 않아요.</p>
      <h3>앞으로 찍는 사진을 JPG로</h3>
      <p>아이폰 <b>설정 → 카메라 → 포맷</b>에서 <b>높은 호환성</b>을 고르면 새로 찍는 사진이 JPG로 저장돼요. 사파리에서 업로드할 사진을 고를 때는 아이폰이 알아서 JPG로 바꿔 주는 경우가 많아서, HEIC 문제는 주로 컴퓨터로 옮긴 파일에서 생겨요.</p>
      <h3>함께 쓰면 좋은 도구</h3>
      <p>원서 사진 규격(3×4cm, 3.5×4.5cm)이나 20~50KB 같은 범위를 맞춰야 하면 <a href="/ko/compress-id-photo.html">증명사진 크기 맞추기</a>나 <a href="/ko/compress-image.html">사진 용량 줄이기</a>에 HEIC 사진을 그대로 올리세요. 사진 여러 장을 PDF 하나로 내야 하면 <a href="/ko/jpg-to-pdf.html">JPG → PDF</a>가 편해요.</p>""",
    faq_title="HEIC JPG 변환",
    faq=[
        ("HEIC를 JPG로 무료로 바꾸려면 어떻게 하나요?", "위에 HEIC 사진을 올리고 화질을 '높게'로 둔 채 JPG로 변환하기를 누르세요. 한 장씩 받거나 ZIP 하나로 받으면 돼요. 회원가입 없이 무료이고, 사진은 내 기기 밖으로 나가지 않아요."),
        ("아이폰 사진이 원서 사이트에 안 올라가요.", "아이폰은 처음 설정이 HEIC 저장이라서, JPG·PNG만 받는 원서·채용·정부 사이트에서 거절돼요. JPG로 바꾸면 해결돼요. 용량 제한도 있으면 용량 제한에서 함께 고르세요."),
        ("JPG로 바꾸면 화질이 떨어지나요?", "'높게(92%)'로 바꾸면 보통 화면에서는 차이가 안 보여요. HEIC가 압축을 더 잘해서 JPG가 HEIC보다 조금 커지는 게 보통이에요. 보낼 용도라면 '보통'이나 '작게'로 가볍게 만들 수 있어요."),
        ("여러 장을 한 번에 바꿀 수 있나요?", "네. 한꺼번에 고르거나 끌어다 놓으면 돼요. 사진마다 같은 이름의 JPG가 생기고, 전체 다운로드(ZIP)로 한 번에 받을 수 있어요."),
        ("촬영 날짜나 위치는 남나요?", "아니요. JPG에는 사진만 담기고 촬영 위치, 촬영 날짜 같은 카메라 정보는 빠져요. 업로드할 때는 오히려 안전하지만, 날짜가 필요하면 원본 HEIC도 함께 보관하세요."),
        ("아이폰에서 처음부터 JPG로 찍으려면요?", "설정 → 카메라 → 포맷에서 '높은 호환성'을 고르세요. 그다음부터 찍는 사진은 JPG로 저장돼요. 이미 찍은 HEIC 사진은 여기서 바꾸면 돼요."),
        ("프로그램을 설치해야 하나요?", "아니요. 이 페이지가 브라우저 안에서 바로 바꿔요. 처음 한 번만 변환 도구를 불러오느라 몇 초 더 걸려요. 윈도우·맥·휴대폰 어디서나 돼요."),
        ("사진이 서버로 올라가나요?", "아니요. 사진은 브라우저 안에서 열고 바꿔요. 처음에 변환 프로그램만 내려받을 뿐, 사진은 내 기기 밖으로 나가지 않아요."),
    ],
)

KO["us-visa-photo.html"] = dict(
    title="미국 비자 사진 만들기 - DS-160 600×600·240KB 규격 무료 | SlimIO",
    desc="DS-160에 올릴 미국 비자 사진을 600×600 정사각형, 240KB 이하 JPG로 만드세요. 머리 크기·눈 높이 가이드까지. 무료, 브라우저에서 처리돼요.",
    keywords="미국 비자 사진, DS-160 사진, 미국 비자 사진 규격, 600x600 사진, 비자 사진 240KB, DS160 사진 업로드 오류, 미국 비자 사진 크기",
    short="미국 비자 사진 만들기 | SlimIO",
    app_name="SlimIO 미국 비자 사진",
    app_desc="DS-160용 미국 비자 사진을 600×600 정사각형, 240KB 이하 JPG로 만드는 무료 도구. 머리 크기와 눈 높이 가이드를 보여 줘요.",
    features=["600×600 정사각형 자르기", "240KB 이하 JPG", "머리 크기 · 눈 높이 가이드", "브라우저에서 처리 (업로드 없음)"],
    h1="미국 비자 사진,<br /><b>600×600 · 240KB 이하.</b>",
    lead="DS-160 규격대로 정사각형으로 자르고, 가이드에 머리를 맞추면 용량 검사를 통과하는 JPG가 나와요.",
    ui=None,
    content="""
      <h2>DS-160용 미국 비자 사진 만드는 방법</h2>
      <ul>
          <li><b>1. 사진 올리기.</b> 미국 비자 600×600과 240KB 제한이 이미 골라져 있어요.</li>
          <li><b>2. 위치 맞추기.</b> 초록색 틀을 끌어 머리가 점선 타원을 채우고, 눈이 두 점선 사이에 오게 하세요.</li>
          <li><b>3. 다운로드.</b> 사진을 올리면 바로 만들어지고, 틀을 옮기면 다시 만들어져요. 600×600px, 240KB 이하의 정사각형 JPG라서 바로 올릴 수 있어요.</li>
      </ul>
      <figure class="demo">
          <div class="demo-row">
              <div class="demo-src"><img src="/img/id-sample.webp" width="900" height="600" loading="lazy" alt="흰 벽 앞에서 찍은 평범한 휴대폰 사진" /><span>휴대폰 사진 · 1.8MB</span></div>
              <div class="demo-arrow" aria-hidden="true">→</div>
              <div class="demo-out"><div><img src="/img/us-visa-sample.webp" width="600" height="600" loading="lazy" alt="600×600 정사각형 비자 사진" /><span>600×600px · JPG</span></div></div>
          </div>
          <figcaption>가상 인물 예시 사진으로 이 페이지에서 만든 결과예요.</figcaption>
      </figure>
      <h3>공식 디지털 사진 규격</h3>
      <ul>
          <li><b>모양·크기:</b> 정사각형, 최소 600×600 ~ 최대 1200×1200 픽셀</li>
          <li><b>파일:</b> JPEG, 240KB 이하</li>
          <li><b>머리 크기:</b> 머리카락 끝부터 턱까지가 사진 높이의 50~69%</li>
          <li><b>배경:</b> 흰색 또는 미색의 단색</li>
          <li><b>최근·무보정:</b> 6개월 이내 촬영, 안경 불가, 얼굴을 바꾸는 디지털 보정 불가</li>
      </ul>
      <p>출처: 미국 국무부 <a href="https://travel.state.gov/content/travel/en/us-visas/visa-information-resources/photos.html" rel="noopener">사진 규정(영문)</a>. 기준은 바뀔 수 있으니 신청 전에 공식 페이지를 확인하세요. 머리 크기·눈 높이를 픽셀로 계산한 표, 압축률 20:1 규정, 업로드가 안 될 때 해결법은 <a href="/ko/guides/us-visa-photo-size.html">미국 비자 사진 규격 총정리</a>에 정리했어요.</p>
      <h3>SlimIO가 하는 일과 하지 않는 일</h3>
      <p>자르기, 크기 맞추기, 용량 줄이기만 해요. 얼굴 보정이나 배경 바꾸기는 하지 않아요. 규정상 어차피 허용되지 않아요. 흰 벽 앞에서 정면을 보고, 그림자 없이 고르게 밝은 곳에서 찍으세요.</p>
      <h3>2×2인치로 인쇄해야 한다면</h3>
      <p>600×600 픽셀을 300dpi로 인쇄하면 정확히 2×2인치(51×51mm)예요. 미국 비자·여권 인화 사진 크기와 같아요.</p>""",
    faq_title="미국 비자 사진 만들기",
    faq=[
        ("DS-160에 올릴 사진 크기는 어떻게 맞추나요?", "이 페이지에 사진을 올리세요. 미국 비자 600×600과 240KB가 이미 골라져 있어요. 틀을 얼굴에 맞추고 아래 결과를 다운로드하면 240KB 이하의 정사각형 JPG예요."),
        ("DS-160에서 사진이 통과되지 않아요.", "흔한 이유는 240KB 초과, 정사각형이 아니거나 600×600보다 작은 크기, 너무 작거나 큰 머리예요. 앞의 세 가지는 이 페이지가 맞춰 주고, 머리 크기는 가이드를 보고 맞추세요."),
        ("미국 비자 사진에 안경을 써도 되나요?", "안 돼요. 의사 소견서가 있는 드문 의료 사유를 빼고는 안경을 쓸 수 없어요."),
        ("배경을 흰색으로 바꿔 주나요?", "아니요. 배경이나 얼굴은 바꾸지 않아요. 디지털로 고친 사진은 받아 주지 않아요. 흰색이나 미색 벽 앞에서 찍어 주세요."),
        ("사진이 서버로 올라가나요?", "아니요. 모든 처리가 브라우저 안에서 이루어져서 사진이 내 기기 밖으로 나가지 않아요."),
    ],
)

def ID_EV(size):
    return f' data-umami-event="id-size" data-umami-event-size="{size}"'


KO["compress-id-photo.html"] = dict(
    title="증명사진 용량 줄이기 — 100KB·50KB 맞추고 원서 규격대로 자르기, 무료 | SlimIO",
    desc="증명사진 용량을 100KB·50KB·200KB처럼 정한 만큼 줄이고, 3×4cm·3.5×4.5cm나 큐넷 300×400·공무원 137×177·한능검 120×160·컴활 400×500 같은 원서 규격대로 잘라 줘요. 가입·설치 없이 무료, 브라우저에서 처리돼요.",
    keywords="증명사진 용량 줄이기, 증명사진 크기 줄이기, 원서 사진 규격, 큐넷 사진 규격, 공무원 원서 사진 규격, 한국사능력검정시험 사진 규격, 컴활 사진 규격, 컴활 사진 용량, ITQ 사진 규격, 반명함 사진 크기, 이력서 사진 용량, 이력서 사진 크기, 잡코리아 이력서 사진, 사람인 이력서 사진, 증명사진 100KB",
    short="증명사진 용량 줄이기 | SlimIO",
    app_name="SlimIO 증명사진 용량 줄이기",
    app_desc="증명사진과 여권사진을 규격에 맞게 자르고 원하는 KB 이하로 줄이는 무료 도구. 브라우저에서 처리돼 사진이 업로드되지 않아요.",
    features=["증명사진 3×4cm · 여권사진 3.5×4.5cm 규격", "원하는 KB 이하로 압축", "가운데 기준 자동 자르기", "위치정보(EXIF) 삭제", "브라우저에서 처리 (업로드 없음)"],
    h1="증명사진,<br /><b>규격도 용량도 한 번에.</b>",
    ui_extra=[
        ('aria-label="Photo size"', 'aria-label="사진 규격"'),
        ('class="preset" data-resize="id-3x4">', f'class="preset" data-resize="id-3x4"{ID_EV("id-3x4")}>'),
        ('class="preset" data-resize="passport">', f'class="preset" data-resize="passport"{ID_EV("passport")}>'),
        ('class="preset" data-resize="custom">', f'class="preset" data-resize="custom"{ID_EV("custom")}>'),
        ("<b>3×4 cm</b><span>ID photo</span>", "<b>3×4cm</b><span>반명함 · 이력서</span>"),
        ("<b>3.5×4.5 cm</b><span>Passport</span>", "<b>3.5×4.5cm</b><span>여권 · 신분증</span>"),
        ("<b>Custom</b><span>Any pixels</span>", "<b>직접 입력</b><span>원하는 픽셀</span>"),
        # Most Korean visitors are on phones: the exam, résumé and visa chips are one group under the drop
        # area (names only; a picked chip shows its pixels), and the paste box is folded into one line
        # (a link to #specs opens it). Picks are Umami `id-size`.
        ('<div class="specs">',
         '<div class="exams" role="group" aria-label="신분증·시험·이력서·비자 사진 규격"><span>신분증·시험·이력서·비자</span>'
         f'<button type="button" class="preset" data-resize="kr-license"{ID_EV("kr-license")}><b>운전면허</b><small>413×531</small></button>'
         f'<button type="button" class="preset" data-resize="kr-passport"{ID_EV("kr-passport")}><b>여권 재발급</b><small>413×531</small></button>'
         f'<button type="button" class="preset" data-resize="kr-resident"{ID_EV("kr-resident")}><b>주민등록증</b><small>413×531</small></button>'
         f'<button type="button" class="preset" data-resize="kr-arc"{ID_EV("kr-arc")}><b>외국인등록증</b><small>413×531</small></button>'
         f'<button type="button" class="preset" data-resize="kr-qnet"{ID_EV("kr-qnet")}><b>큐넷</b><small>300×400</small></button>'
         f'<button type="button" class="preset" data-resize="kr-gosi"{ID_EV("kr-gosi")}><b>공무원</b><small>137×177</small></button>'
         f'<button type="button" class="preset" data-resize="kr-history"{ID_EV("kr-history")}><b>한능검</b><small>120×160</small></button>'
         f'<button type="button" class="preset" data-resize="kr-korcham"{ID_EV("kr-korcham")}><b>컴활·워드</b><small>400×500</small></button>'
         f'<button type="button" class="preset" data-resize="kr-kpc"{ID_EV("kr-kpc")}><b>ITQ</b><small>225×300</small></button>'
         f'<button type="button" class="preset" data-resize="kr-toeic"{ID_EV("kr-toeic")}><b>토익</b><small>300×400</small></button>'
         f'<button type="button" class="preset" data-resize="kr-teps"{ID_EV("kr-teps")}><b>텝스</b><small>126×165</small></button>'
         f'<button type="button" class="preset" data-resize="cn-hsk"{ID_EV("cn-hsk")}><b>HSK 사무국</b><small>115×150</small></button>'
         f'<button type="button" class="preset" data-resize="cn-hsk-center"{ID_EV("cn-hsk-center")}><b>HSK 센터</b><small>177×236</small></button>'
         f'<button type="button" class="preset" data-resize="kr-jlpt-yeongnam"{ID_EV("kr-jlpt-yeongnam")}><b>JLPT 영남</b><small>360×480</small></button>'
         f'<button type="button" class="preset" data-resize="kr-kuksiwon"{ID_EV("kr-kuksiwon")}><b>국시원</b><small>413×531</small></button>'
         f'<button type="button" class="preset" data-resize="kr-jobkorea"{ID_EV("kr-jobkorea")}><b>잡코리아</b><small>103×132</small></button>'
         f'<button type="button" class="preset" data-resize="kr-saramin"{ID_EV("kr-saramin")}><b>사람인</b><small>100×140</small></button>'
         f'<button type="button" class="preset" data-resize="cn-visa"{ID_EV("cn-visa")}><b>중국 비자</b><small>354×472</small></button>'
         f'<button type="button" class="preset" data-resize="in-evisa"{ID_EV("in-evisa")}><b>인도 비자</b><small>600×600</small></button>'
         f'<button type="button" class="preset" data-resize="vn-evisa"{ID_EV("vn-evisa")}><b>베트남 비자</b><small>472×709</small></button>'
         f'<button type="button" class="preset" data-resize="uk-eta"{ID_EV("uk-eta")}><b>영국 ETA</b><small>600×750</small></button>'
         '</div>\n'
         '           <details class="specs" id="pastebox">'),
        ('<label for="specs">📋 원서의 사진 규격 붙여넣기 <small>(선택)</small></label>\n               <textarea id="specs"',
         '<summary data-umami-event="id-paste">📋 원서의 사진 규격 붙여넣기 <small>(목록에 없을 때)</small></summary>\n               <textarea id="specs" aria-label="원서의 사진 규격"'),
        ('<div class="specs-out" id="specsout" hidden></div>\n           </div>',
         '<div class="specs-out" id="specsout" hidden></div>\n           </details>'),
        # a shorter hero, without the badge row, so a laptop shows the whole upload box too
        ('<div class="hero">', '<div class="hero tight">'),
        ('\n           <div class="trust-row">\n               <span>⚡ Instant</span>\n               <span>🔒 Private</span>\n'
         '               <span>🆓 Free</span>\n               <span>📦 No install</span>\n           </div>', ''),
    ],
    lead="3×4cm·3.5×4.5cm, 큐넷·공무원·한능검·컴활 원서 규격으로 자르고 용량 제한까지 맞춰요. 설치 없이, 무료로.",
    # sizes for other countries (US visa has its own page, the Indian exams, Pakistani passports and
    # India's OCI card are on the English page) and plain long-side sizes, which an ID photo never needs
    drop_options=["1920", "1280", "800", "us-visa", "bank-photo", "upsc-photo", "pk-passport", "oci-photo"],
    ui=None,
    content="""
      <h2>증명사진 용량 줄이는 방법</h2>
      <ul>
          <li><b>1. 사진 올리기.</b> 증명사진 3×4cm 규격과 100KB가 이미 골라져 있어요.</li>
          <li><b>2. 접수 조건에 맞추기.</b> 여권·신분증용이면 크기 조절을 여권사진 3.5×4.5cm로, 용량은 공고문에 적힌 제한(예: 50KB, 200KB)으로 바꾸세요.</li>
          <li><b>3. 자르기 틀 맞추기.</b> 초록색 틀을 얼굴로 끌어 오고, 확대해서 머리가 점선 안에 들어오게 하세요.</li>
          <li><b>4. 다운로드.</b> 사진을 올리면 자르기, 크기 맞추기, 용량 줄이기가 바로 돼요. 틀을 옮기거나 규격을 바꾸면 결과도 다시 만들어져요.</li>
      </ul>
      <figure class="demo">
          <div class="demo-row">
              <div class="demo-src"><img src="/img/id-sample.webp" width="900" height="600" loading="lazy" alt="인물이 한쪽에 치우친 평범한 휴대폰 사진" /><span>휴대폰 사진 · 1.8MB</span></div>
              <div class="demo-arrow" aria-hidden="true">→</div>
              <div class="demo-out">
                  <div><img src="/img/id-sample-3x4.webp" width="354" height="472" loading="lazy" alt="3×4cm · 30KB" /><span>3×4cm · 30KB</span></div>
                  <div><img src="/img/id-sample-passport.webp" width="413" height="531" loading="lazy" alt="3.5×4.5cm · 38KB" /><span>3.5×4.5cm · 38KB</span></div>
              </div>
          </div>
          <figcaption>이 페이지로 만든 결과예요. 틀을 얼굴로 옮기고 살짝 확대한 뒤 100KB 이하로 저장했어요. (가상 인물 예시 사진)</figcaption>
      </figure>
      <h3>증명사진 규격 한눈에 보기</h3>
      <ul>
          <li><b>3×4cm (반명함)</b> → 354×472px. 이력서, 입사지원서, 자격시험 접수에 많이 써요.</li>
          <li><b>3.5×4.5cm (여권용)</b> → 413×531px. 여권, 주민등록증, 운전면허증에 쓰는 크기예요.</li>
      </ul>
      <p>두 규격 모두 300dpi로 저장돼서 파일 정보에도 그 크기(cm)로 나오고, 그 크기로 인쇄해도 선명해요. 접수 사이트마다 요구하는 크기와 용량이 다를 수 있으니 공고문의 안내를 꼭 확인하세요.</p>
      <h3>시험 원서별 사진 규격</h3>
      <p>위의 <b>신분증·시험·이력서·비자</b> 버튼을 누르면 픽셀 크기와 용량이 한 번에 맞춰져요. 링크로 바로 열 수도 있어요.</p>
      <ul>
          <li><b>큐넷 (국가기술자격·전문자격)</b> → 300×400px 이상, JPG, 200KB 이하. <a href="/ko/compress-id-photo.html?resize=kr-qnet">큐넷 규격으로 열기</a></li>
          <li><b>국가직 공무원 원서</b> → 3.5×4.5cm(137×177px), JPG·PNG, 350KB 미만(국가공무원 채용시스템 안내). <a href="/ko/compress-id-photo.html?resize=kr-gosi">공무원 규격으로 열기</a></li>
          <li><b>한국사능력검정시험</b> → 약 3×4cm(120×160px), JPG. <a href="/ko/compress-id-photo.html?resize=kr-history">한능검 규격으로 열기</a></li>
          <li><b>컴활·워드프로세서 (대한상공회의소)</b> → 400×500px(1:1.25), JPG·PNG, 50KB 이하. <a href="/ko/compress-id-photo.html?resize=kr-korcham">컴활 규격으로 열기</a></li>
          <li><b>ITQ·GTQ (한국생산성본부 KPC)</b> → 가로 115~235·세로 150~315px, 500KB 이하. <a href="/ko/compress-id-photo.html?resize=kr-kpc">ITQ 규격으로 열기</a></li>
          <li><b>토익·토익스피킹</b> → JPG 6MB 이하. 등록 창이 3:4로 잘라 300×400px로 저장하고 얼굴 크기를 검사해요. <a href="/ko/compress-id-photo.html?resize=kr-toeic">토익 규격으로 열기</a> · <a href="/ko/guides/language-test-photo.html">토익·텝스 사진 규격</a></li>
          <li><b>텝스</b> → 3×4cm(126×165px), JPG 50KB 이하. <a href="/ko/compress-id-photo.html?resize=kr-teps">텝스 규격으로 열기</a></li>
          <li><b>HSK</b> → 접수처마다 달라요. HSK한국사무국은 115×150px, HSK시험센터는 177×236px(3×4cm), 둘 다 JPG 50KB 이상이에요. <a href="/ko/compress-id-photo.html?resize=cn-hsk">사무국 규격으로 열기</a> · <a href="/ko/compress-id-photo.html?resize=cn-hsk-center">시험센터 규격으로 열기</a> · <a href="/ko/guides/hsk-photo.html">HSK 사진 규격</a></li>
          <li><b>JLPT (일본어능력시험)</b> → 시험 볼 지역마다 달라요. 서울·제주(서울실시위원회)는 JPG, 3.5×4.5cm 비율, 1MB 이하예요. 영남(부산실시위원회)은 360×480px, 30~200KB예요. <a href="/ko/compress-id-photo.html?resize=kr-passport">서울·제주 규격으로 열기</a> · <a href="/ko/compress-id-photo.html?resize=kr-jlpt-yeongnam">영남 규격으로 열기</a> · <a href="/ko/guides/jlpt-photo.html">JLPT 사진 규격</a></li>
          <li><b>경찰·소방 공채</b> → 순경은 6개월 이내 여권용 3.5×4.5cm(경찰청 인터넷 원서접수), 소방은 137×177px JPG(국가공무원 채용시스템)예요. <a href="/ko/compress-id-photo.html?resize=passport">순경 규격으로 열기</a> · <a href="/ko/compress-id-photo.html?resize=kr-gosi">소방 규격으로 열기</a> · <a href="/ko/guides/police-fire-exam-photo.html">경찰·소방 사진 규격</a></li>
          <li><b>국시원 (간호사·요양보호사·간호조무사 등 보건의료인 국가시험)</b> → JPG, 276×354px 이상, 200dpi 이상. 면허증에도 쓰이는 사진이라 413×531px(3.5×4.5cm, 300dpi), 높은 화질로 저장해요. 셀프·휴대폰 촬영 사진은 안 받아요. <a href="/ko/compress-id-photo.html?resize=kr-kuksiwon">국시원 규격으로 열기</a> · <a href="/ko/guides/kuksiwon-photo.html">국시원 사진 규격</a></li>
          <li><b>운전면허 갱신·재발급 (안전운전 통합민원)</b> → 3.5×4.5cm, 413×531px 권장(가로 395~431·세로 507~550px만 올라가요), JPG 500KB 이하. <a href="/ko/compress-id-photo.html?resize=kr-license">운전면허 규격으로 열기</a> · <a href="/ko/guides/driver-license-photo.html">운전면허 사진 규격</a></li>
          <li><b>여권 (구청·시청 방문 신청, 첫 여권)</b> → 3.5×4.5cm 인화 사진 1장, 머리 길이 3.2~3.6cm, 6개월 이내, 흰 배경. 귀는 머리카락에 가려도 돼요. 아기도 기준이 같고 36개월 이하만 입을 조금 벌려도 돼요. <a href="/ko/guides/passport-photo-size.html">여권사진 규격</a> · <a href="/ko/guides/baby-passport-photo.html">아기 여권사진 규격</a></li>
          <li><b>여권 재발급 (정부24)</b> → 3.5×4.5cm, 413×531px 권장(가로 395~431·세로 507~550px), JPG 500KB 이하, 머리 길이 3.2~3.6cm. <a href="/ko/compress-id-photo.html?resize=kr-passport">여권 재발급 규격으로 열기</a> · <a href="/ko/guides/passport-photo-online.html">여권 온라인 사진 규격</a></li>
          <li><b>주민등록증 (정부24 온라인 신청)</b> → 3.5×4.5cm, JPG만, 1MB 이하·900×1200px 이내(신규 발급 작성 예시). 413×531px, 500KB 아래로 맞춰요. <a href="/ko/compress-id-photo.html?resize=kr-resident">주민등록증 규격으로 열기</a> · <a href="/ko/guides/resident-card-photo.html">주민등록증 사진 규격</a></li>
          <li><b>외국인등록증 (출입국·외국인관서 방문 신청)</b> → 3.5×4.5cm, 얼굴 길이 2.5~3.5cm, 양쪽 귀가 보이게. 인화한 사진을 내고, 하이코리아 전자민원 사진 파일은 95KB 이하 JPG예요. <a href="/ko/compress-id-photo.html?resize=kr-arc">외국인등록증 규격으로 열기</a> · <a href="/ko/guides/foreign-resident-card-photo.html">외국인등록증 사진 규격</a></li>
          <li><b>반명함 (원서·이력서·기관 공고)</b> → 대부분 3×4cm, 300dpi 파일로 354×472px. 3.5×4.5cm를 반명함이라 쓴 공고도 있으니 숫자가 적혀 있으면 그 숫자를 따라요. <a href="/ko/compress-id-photo.html?resize=id-3x4">3×4 규격으로 열기</a> · <a href="/ko/guides/half-size-photo.html">반명함 사진 크기</a></li>
          <li><b>대입 수시·정시 원서 (진학어플라이·유웨이어플라이)</b> → 반명함 3×4cm, JPG. 찍은 기한은 대학마다 달라요(진학어플라이 안내 3개월, 2027 정시 연세대·한성대 6개월). 수능 응시원서는 여권용 3.5×4.5cm. <a href="/ko/compress-id-photo.html?resize=id-3x4">3×4 규격으로 열기</a> · <a href="/ko/guides/university-application-photo.html">대입 원서 사진 규격</a></li>
          <li><b>중국 비자 (중국비자신청서비스센터 온라인 신청)</b> → JPG 354×472~420×560px, 40~120KB, 흰색 배경. 머리 위치 기준을 재는 354×472px로 맞춰요. <a href="/ko/compress-id-photo.html?resize=cn-visa">중국 비자 규격으로 열기</a> · <a href="/ko/guides/china-visa-photo.html">중국 비자 사진 규격</a></li>
          <li><b>인도 e-비자</b> → 정사각형 JPG, 350×350px 이상, 10KB~1MB(1MB = 1,000,000바이트). 600×600px, 500KB 아래로 맞춰요. <a href="/ko/compress-id-photo.html?resize=in-evisa">인도 비자 규격으로 열기</a> · <a href="/ko/guides/india-visa-photo.html">인도 비자 사진 규격</a></li>
          <li><b>베트남 e-비자</b> → 4×6cm JPG, 2MB 미만(10KB보다 작아도 막혀요), 흰 배경. 472×709px, 10KB~1MB로 맞춰요. <a href="/ko/compress-id-photo.html?resize=vn-evisa">베트남 비자 규격으로 열기</a> · <a href="/ko/guides/vietnam-evisa-photo.html">베트남 비자 사진 규격</a></li>
          <li><b>영국 ETA (전자여행허가, 온라인 신청)</b> → JPG, 가로 600·세로 750px 이상, 50KB~6MB, 밝은 단색 배경. 그 크기로 맞추고 50KB 아래로 내려가지 않게 저장해요. <a href="/ko/compress-id-photo.html?resize=uk-eta">영국 ETA 규격으로 열기</a></li>
      </ul>
      <h3>이력서 사진 규격 (잡코리아·사람인)</h3>
      <p>위의 <b>잡코리아</b>·<b>사람인</b> 버튼을 누르면 취업 사이트가 안내하는 픽셀로 맞춰져요.</p>
      <ul>
          <li><b>잡코리아</b> → 103×132px 권장. 150×210px를 넘으면 등록이 안 돼요(GIF·JPG·PNG, 5MB 이내). <a href="/ko/compress-id-photo.html?resize=kr-jobkorea">잡코리아 규격으로 열기</a></li>
          <li><b>사람인</b> → 100×140px 권장, JPG·GIF, 10MB 이내. <a href="/ko/compress-id-photo.html?resize=kr-saramin">사람인 규격으로 열기</a></li>
          <li><b>한글·워드 이력서 양식</b> → 사진 칸이 3×4cm라면 354×472px로 저장해서 넣으세요.</li>
      </ul>
      <p>사이트별 차이와 사진이 안 올라갈 때 확인할 것은 <a href="/ko/guides/resume-photo-size.html">이력서 사진 크기 총정리</a>에 있어요.</p>
      <p>컴활 사진이 "50kbyte를 초과할 수 없습니다"로 안 올라간다면 <a href="/ko/guides/computer-certificate-photo-size.html">컴활·워드·ITQ 사진 규격</a>을 보세요. 여권·토익까지 포함한 규격 표와 출처는 <a href="/ko/guides/exam-application-photo-size.html">원서 사진 규격 총정리</a>에 있어요. 2026년 10월 각 접수 사이트 안내 기준이에요. 지방직·기업 채용처럼 규격이 다른 곳은 위의 <b>원서의 사진 규격 붙여넣기</b>를 누르고, 공고문의 문장을 그대로 붙여 넣으면 숫자를 읽어서 맞춰 줘요.</p>
      <h3>“150×200 픽셀”처럼 픽셀로 정해져 있다면</h3>
      <p>cm 대신 픽셀로 규격을 적어 둔 접수 사이트도 많아요. 크기 조절에서 <b>픽셀 직접 입력</b>을 고르고 가로·세로를 입력하세요. 틀을 얼굴에 맞춰 옮기면 그 비율로 잘라서 정확히 그 픽셀 크기로, 용량 제한 안에 맞춰 저장해요.</p>
      <h3>잘 잘리게 찍는 팁</h3>
      <p>밝고 단색인 벽 앞에서 정면으로 찍으세요. 자르는 위치는 직접 정할 수 있으니 얼굴이 사진 한쪽에 있어도 괜찮아요. 머리(정수리~턱)가 사진 높이의 70% 정도를 차지하고 위에 약간 여백이 있으면 좋아요. 점선 타원이 대략 그 크기예요. 여권 규격을 고르면 타원이 규정 크기(머리카락을 뺀 정수리부터 턱까지 3.2~3.6cm)로 커지니 머리가 타원을 꽉 채우게 확대하세요. 여권 사진은 흰색 배경이어야 하니 흰 벽 앞에서 찍는 게 안전해요. 정부24 여권 재발급용 파일 규격(413×531, 500KB 이하 JPG)은 <a href="/ko/guides/passport-photo-online.html">여권 재발급 온라인 사진 규격</a>에 정리했어요.</p>
      <h3>안심하고 제출하세요</h3>
      <p>모든 처리는 브라우저 안에서 이루어져서 사진이 서버로 올라가지 않아요. 다시 저장하면서 촬영 위치(GPS)나 기종 같은 정보(EXIF)도 지워져요.</p>""",
    faq_title="증명사진 용량 줄이기",
    faq=[
        ("증명사진 용량을 줄이려면 어떻게 하나요?", "이 페이지에 사진을 올리면 바로 줄어든 사진과 다운로드 버튼이 나와요. 증명사진 3×4cm 규격과 100KB가 기본으로 골라져 있고, 접수 사이트에 맞게 규격과 용량을 바꾸면 결과도 바로 바뀌어요."),
        ("증명사진은 몇 KB로 줄여야 하나요?", "사이트마다 달라요. 50KB, 100KB, 200KB 이하가 흔하니 공고문을 확인하고 목표 용량에서 고르세요. 그 안에서 가장 좋은 화질로 맞춰 드려요."),
        ("반명함과 여권사진 크기는 어떻게 다른가요?", "반명함은 3×4cm(354×472px)이고, 여권·주민등록증·운전면허증용은 3.5×4.5cm(413×531px)예요."),
        ("사이트에서 150×200 픽셀로 올리라고 해요.", "크기 조절에서 픽셀 직접 입력을 고르고 가로 150, 세로 200을 입력한 뒤 목표 용량을 고르세요. 비율에 맞게 잘라서 정확히 150×200px로 저장해요."),
        ("큐넷 사진은 어떻게 맞추나요?", "시험 원서 줄의 큐넷 버튼을 누르세요. 300×400px, 200KB 이하로 맞춰져요. 틀을 얼굴에 맞추고 다운로드하면 큐넷에 바로 올릴 수 있는 JPG예요."),
        ("공무원 원서 사진 규격은요?", "국가직 원서는 3.5×4.5cm, 137×177px JPG예요. 공무원 버튼을 누르면 그 크기에 100KB 이하로 맞춰져요. 지방직 등 다른 시험은 공고문의 규격을 확인하세요."),
        ("얼굴이 사진 가운데에 있지 않아요.", "괜찮아요. 사진을 올린 뒤 초록색 틀을 얼굴로 끌어 오고, 확대로 머리가 점선 안에 들어오게 맞추세요. 다운로드하면 정확히 그 부분이 저장돼요."),
    ],
)

KO["signature-image.html"] = dict(
    title="서명 이미지 만들기 - 서명 용량 20KB 줄이기, 투명 PNG 무료 | SlimIO",
    desc="서명을 직접 그리거나 종이에 쓴 서명 사진을 올려서 배경을 지우고, 원서 규격(예: 10~20KB, 140×60px)에 맞는 JPG나 투명 PNG로 만드세요. 무료, 브라우저에서 처리돼요.",
    keywords="서명 이미지 만들기, 서명 용량 줄이기, 서명 20KB, 서명 투명 PNG, 서명 사진 배경 제거, 전자서명 이미지, 원서 서명 스캔",
    short="서명 이미지 만들기 | SlimIO",
    app_name="SlimIO 서명 이미지 만들기",
    app_desc="서명을 그리거나 사진으로 올려 배경을 지우고, 원하는 픽셀 크기와 용량(KB)의 JPG·투명 PNG로 만드는 무료 도구. 브라우저에서 처리돼요.",
    features=["직접 그려서 서명", "종이 서명 사진 배경 정리", "JPG · 투명 PNG", "정확한 픽셀 크기", "20KB 이하 · 10~20KB 맞추기", "브라우저에서 처리 (업로드 없음)"],
    h1="서명 이미지,<br /><b>규격에 딱 맞게.</b>",
    lead="직접 그리거나 종이에 쓴 서명을 찍어 올리세요. 원서가 요구하는 픽셀과 용량의 깨끗한 JPG·투명 PNG로 만들어요.",
    ui=[
        ('data-mode="draw">✍️ Draw<', 'data-mode="draw">✍️ 직접 그리기<'),
        ('data-mode="upload">📷 Paper signature photo<', 'data-mode="upload">📷 종이 서명 사진<'),
        ("Want to sign a PDF document instead? ", "PDF 문서에 바로 서명하려면 "),
        (">Sign PDF →</a>", ">PDF 서명 →</a>"),
        ("Upload forms usually accept only JPG. For putting on documents, a transparent PNG looks cleaner.", "원서 사이트는 대부분 JPG만 받아요. 문서에 넣을 서명은 투명한 PNG가 깔끔해요."),
        (">✍️ Use this signature to sign a PDF →<", ">✍️ 이 서명으로 PDF에 서명하기 →<"),
        ('aria-label="Signature pad"', 'aria-label="서명 입력판"'),
        ("📋 Paste your form's requirements <small>(optional)</small>", "📋 원서 안내문 붙여넣기 <small>(선택)</small>"),
        ('placeholder="e.g. Signature 140 x 60 pixels, file size between 10 KB and 20 KB, JPG format"', 'placeholder="예: 서명 140 x 60 픽셀, 파일 크기 10KB~20KB, JPG"'),
        (">Custom range…<", ">직접 입력…<"),
        ('<label for="kmin">From</label>', '<label for="kmin">최소</label>'), ('<label for="kmax">to</label>', '<label for="kmax">최대</label>'),
        ("✍️ Tap here to sign", "✍️ 여기를 눌러 서명하기"),
        ('title="Black ink"', 'title="검은색"'),
        ('title="Blue ink"', 'title="파란색"'),
        ('id="clear">Clear<', 'id="clear">지우기<'),
        ("Choose a photo or scan of your signature<small>Signed on plain white paper, in good light</small>", "서명 사진이나 스캔 고르기<small>흰 종이에 쓴 서명을 밝은 곳에서 찍어 주세요</small>"),
        ("Clean up background (paper becomes white)", "배경 정리 (종이를 흰색으로)"),
        ("<label>Size</label>", "<label>크기</label>"),
        (">Trim to the signature<", ">서명에 맞게 자르기<"),
        (">Exact size in pixels…<", ">픽셀 직접 입력…<"),
        ('<optgroup label="Bank exams (IBPS / SBI)">', '<optgroup label="인도 은행 시험 (IBPS / SBI)">'),
        (">Signature — 140×60 px, 10–20KB<", ">서명 — 140×60px, 10~20KB<"),
        (">Left thumb impression — 240×240 px, 20–50KB<", ">왼손 엄지 지문 — 240×240px, 20~50KB<"),
        (">Handwritten declaration — 800×400 px, 50–100KB<", ">손글씨 서약문 — 800×400px, 50~100KB<"),
        ('<optgroup label="Other Indian exams">', '<optgroup label="인도 기타 시험">'),
        (">RRB signature — 30–49KB, at least 140×60 px<", ">RRB 서명 — 30~49KB, 최소 140×60px<"),
        (">SSC signature — 10–20KB, about 6×2 cm<", ">SSC 서명 — 10~20KB, 약 6×2cm<"),
        (">UPSC signature (3 times) — 20–100KB, 500×500 px<", ">UPSC 서명(세 번) — 20~100KB, 500×500px<"),
        (">NEET signature — 10–100KB<", ">NEET 서명 — 10~100KB<"),
        (">UGC NET signature — 10–50KB<", ">UGC NET 서명 — 10~50KB<"),
        ('<optgroup label="Visas and citizenship">', '<optgroup label="비자·국적">'),
        (">India OCI card signature — 600×200 px, under 200KB<", ">인도 OCI 카드 서명 — 600×200px, 200KB 이하<"),
        (">20–50KB<", ">20~50KB<"), (">50–100KB<", ">50~100KB<"),
        ('<label for="cw">Width</label>', '<label for="cw">가로</label>'), ('<label for="ch">Height</label>', '<label for="ch">세로</label>'),
        ("<label>File size</label>", "<label>파일 용량</label>"),
        ('<option value="">No limit</option>', '<option value="" selected>제한 없음</option>'),
        ('<option value="10-20" selected>10–20KB</option>', '<option value="10-20">10~20KB</option>'),
        (">Under 20KB<", ">20KB 이하<"), (">Under 50KB<", ">50KB 이하<"), (">Under 100KB<", ">100KB 이하<"),
        ("Check the form's instructions — many ask for a signature between 10KB and 20KB.", "원서 안내를 확인하세요. 서명은 10~20KB를 요구하는 경우가 많아요."),
        ("<label>Format</label>", "<label>저장 형식</label>"),
        ('<option value="jpeg" selected>JPG — white background</option>', '<option value="jpeg">JPG — 흰 배경</option>'),
        ('<option value="png">PNG — transparent background</option>', '<option value="png" selected>PNG — 투명 배경</option>'),
        (">Make signature image</button>", ">서명 이미지 만들기</button>"),
        ('alt="Your signature image"', 'alt="만든 서명 이미지"'),
        ("↓ Download signature", "↓ 서명 다운로드"),
    ],
    content="""
      <h2>서명 이미지 만드는 방법</h2>
      <ul>
          <li><b>1. 그리거나 올리기.</b> 손가락이나 마우스로 서명하거나, 흰 종이에 쓴 서명을 찍어 ‘종이 서명 사진’으로 올리세요.</li>
          <li><b>2. 크기 고르기.</b> 서명에 맞게 자르거나, 원서가 요구하는 픽셀(예: 140×60)을 직접 입력하세요.</li>
          <li><b>3. 용량과 형식 고르기.</b> 기본은 투명 PNG예요. 원서 사이트에 올릴 거라면 JPG와 요구 용량(예: 10~20KB)을 고르세요.</li>
          <li><b>4. 만들고 다운로드.</b> 미리보기 아래 나오는 크기와 용량을 확인한 뒤 제출하세요.</li>
      </ul>
      <div class="sig-demo">
          <div><img src="/img/sig-demo-photo.webp" width="600" height="400" loading="lazy" alt="종이에 쓴 서명을 찍은 사진" /><span>종이 서명을 폰으로 찍은 사진</span></div>
          <div class="arr" aria-hidden="true">→</div>
          <div><div class="out"><img src="/img/sig-demo-out.webp" width="600" height="182" loading="lazy" alt="배경을 지운 투명 서명 이미지" /></div><span>배경 정리 · 자르기 · 투명 PNG</span></div>
      </div>
      <h3>원서의 서명 규격</h3>
      <p>시험 접수, 채용, 관공서 온라인 신청에서는 서명을 JPG 10~20KB로, 때로는 “140×60 픽셀”이나 “3.5×1.5cm”처럼 크기까지 정해서 요구해요. 기준은 원서와 연도마다 바뀔 수 있으니 공고문의 숫자를 꼭 따르세요.</p>
      <h3>깨끗한 서명 사진 찍는 팁</h3>
      <ul>
          <li>줄이나 격자가 없는 흰 종이에 검은색이나 진한 파란색 펜으로 쓰세요.</li>
          <li>낮이나 밝은 조명 아래에서, 바로 위에서 폰 그림자가 지지 않게 찍으세요.</li>
          <li>서명이 사진의 대부분을 차지하게 찍으면 좋아요. 나머지는 자동으로 잘라요.</li>
      </ul>
      <h3>사진도 같이 내야 한다면</h3>
      <p>원서는 서명과 함께 증명사진도 요구하는 경우가 많아요. <a href="/ko/compress-id-photo.html">증명사진 용량 줄이기</a>로 3×4·3.5×4.5cm 규격과 용량을 맞추거나, <a href="/ko/sign-pdf.html">PDF 서명</a>으로 문서에 바로 서명을 넣을 수 있어요.</p>
      <h3>증명서·서류도 PDF로 올려야 한다면</h3>
      <p>원서 사이트는 졸업증명서, 자격증 사본 같은 서류에도 용량 제한을 두는 경우가 많아요. <a href="/ko/compress-pdf-to-100kb.html">PDF 100KB 이하로 줄이기</a>, <a href="/ko/compress-pdf-to-200kb.html">200KB</a>, <a href="/ko/compress-pdf-to-500kb.html">500KB</a>, <a href="/ko/compress-pdf-to-1mb.html">1MB</a>로 정확히 맞출 수 있고, 글자는 읽을 수 있게 유지돼요.</p>""",
    faq_title="서명 이미지 만들기",
    faq=[
        ("서명을 20KB 이하로 줄이려면 어떻게 하나요?", "서명을 그리거나 사진으로 올리고, 파일 용량에서 20KB 이하(또는 10~20KB)를 고른 뒤 서명 이미지 만들기를 누르세요. 빈 공간을 잘라 내고 그 용량 안에서 가장 선명하게 만들어요."),
        ("“10KB 이상 20KB 이하”처럼 최소 용량도 있어요.", "10~20KB를 고르세요. 20KB 안에서 가장 좋은 화질로 만들고, 그래도 10KB보다 작으면 파일에 무해한 여백 데이터를 더해서 최소 용량을 맞춰요. 이미지 자체는 바뀌지 않아요."),
        ("종이에 쓴 서명 사진을 깨끗하게 만들 수 있나요?", "네. 흰 종이에 진한 펜으로 서명하고 밝은 곳에서 찍어 올리세요. 배경 정리를 켜 두면 종이를 흰색(PNG는 투명)으로 바꾸고 서명 부분만 잘라 줘요."),
        ("투명 배경 서명을 만들 수 있나요?", "네. 저장 형식에서 PNG — 투명 배경을 고르세요. 문서에 얹기 좋아요. 다만 원서 사이트는 JPG만 받는 경우가 많고, JPG는 항상 흰 배경이에요."),
        ("서명이 서버로 올라가나요?", "아니요. 그리기, 배경 정리, 크기 조절이 모두 브라우저 안에서 이루어져서 서명이 내 기기 밖으로 나가지 않아요."),
    ],
)

KO["stamp-image.html"] = dict(
    title="도장 이미지 만들기 - 도장 배경 지우기, 투명 PNG·이름 도장·회사 직인 무료 | SlimIO",
    desc="종이에 찍은 도장이나 회사 직인을 폰으로 찍어 올리면 흰 배경을 지우고 인주만 남긴 투명 PNG로 만들어요. 한글·워드·PDF에 바로 넣을 수 있고, 도장이 없으면 원형·사각 이름 도장이나 회사 직인도 만들어요. 무료, 브라우저에서 처리돼요.",
    keywords="도장 이미지 만들기, 도장 배경 지우기, 도장 배경 제거, 도장 png 만들기, 도장 배경 투명하게, 전자도장 만들기 무료, 이름 도장 만들기, 직인 이미지 만들기, 회사 직인 만들기, 직인 만들기 무료",
    short="도장 이미지 만들기 | SlimIO",
    app_name="SlimIO 도장 이미지 만들기",
    app_desc="도장 사진의 종이 배경을 지우고 인주만 남겨 투명 PNG로 만들거나, 이름이나 회사 이름으로 원형·사각 도장·직인을 만드는 무료 도구. 브라우저에서 처리돼요.",
    features=["도장 사진 흰 배경 지우기", "빨간 인주만 남기기 (글씨·그림자 제거)", "원형·사각 이름 도장", "회사 직인 (사각·원형, 대표이사인)", "투명 PNG", "브라우저에서 처리 (업로드 없음)"],
    h1="도장 이미지,<br /><b>배경 없이 깔끔하게.</b>",
    lead="종이에 찍은 도장이나 직인을 폰으로 찍어 올리세요. 종이는 지우고 인주만 남겨서 어느 문서에나 얹을 수 있는 투명 PNG로 만들어요. 도장이 없으면 이름 도장이나 회사 직인도 만들 수 있어요.",
    ui=[
        ("Want to stamp a PDF directly? ", "PDF에 바로 도장을 찍으려면 "),
        (">Sign PDF →</a>", ">PDF 도장 넣기 →</a>"),
        ('data-mode="photo">📷 Stamp photo<', 'data-mode="photo">📷 도장 사진<'),
        ('data-mode="make">🔴 Make a name seal<', 'data-mode="make">🔴 이름 도장 만들기<'),
        ("Choose a photo of your stamp<small>Stamped on plain white paper, taken in good light</small>", "도장 찍은 사진 고르기<small>흰 종이에 찍어서 밝은 곳에서 찍어 주세요</small>"),
        ('placeholder="Your name"', 'placeholder="이름 (예: 홍길동)"'),
        ("Add “인” after a Korean name (홍길동인)", "이름 뒤에 ‘인’ 붙이기 (홍길동인)"),
        ('data-mode="company">🏢 Make a company seal<', 'data-mode="company">🏢 회사 직인 만들기<'),
        ('placeholder="Company name"', 'placeholder="회사 이름 (예: 주식회사 예시상사)"'),
        ('<label for="suffix">Ending for a Korean company seal</label>', '<label for="suffix">끝에 붙일 글자</label>'),
        (">대표이사인 (the CEO's seal)<", ">대표이사인<"),
        (">대표이사지인 (the CEO's seal, 之印)<", ">대표이사지인<"),
        (">지인 (the company's seal)<", ">지인 (예시상사지인)<"),
        (">인 (seal)<", ">인 (예시상사인)<"),
        (">No ending<", ">붙이지 않기<"),
        ('<label for="colour">Ink colour</label>', '<label for="colour">인주 색</label>'),
        (">Clean red — keep only the red ink<", ">선명한 빨강 — 빨간 인주만 남기기<"),
        (">Keep the photo's colour<", ">사진 색 그대로<"),
        (">Black<", ">검은색<"),
        ("Clean red also removes printed text, pen lines and shadows around a red stamp.", "선명한 빨강을 고르면 빨간 도장 주변의 인쇄 글씨, 펜 선, 그림자도 같이 지워져요."),
        ('<label for="size">Size</label>', '<label for="size">크기</label>'),
        (">300 px — small file<", ">300px — 작은 파일<"),
        (">600 px — sharp when printed<", ">600px — 인쇄해도 선명<"),
        (">1000 px — large<", ">1000px — 크게<"),
        (">Make stamp image</button>", ">도장 이미지 만들기</button>"),
        ('alt="Your stamp image"', 'alt="만든 도장 이미지"'),
        ("↓ Download stamp (PNG)", "↓ 도장 다운로드 (PNG)"),
        (">🔴 Stamp a PDF with it →<", ">🔴 이 도장을 PDF에 찍기 →<"),
    ],
    content="""
      <h2>도장 이미지 만드는 방법</h2>
      <ul>
          <li><b>1. 흰 종이에 찍기.</b> 줄이나 글씨가 없는 흰 종이에 도장을 꾹 눌러 찍으세요.</li>
          <li><b>2. 사진 찍기.</b> 바로 위에서, 낮이나 밝은 조명 아래에서 폰 그림자가 지지 않게 찍으세요. 도장이 사진의 대부분을 차지하면 좋아요.</li>
          <li><b>3. 올리고 만들기.</b> ‘도장 사진’에서 사진을 고르고 도장 이미지 만들기를 누르세요. 종이는 투명해지고 인주 부분에 맞춰 잘려요.</li>
          <li><b>4. PNG 다운로드.</b> 한글·워드·파워포인트에 그림으로 넣거나, 결과 아래 ‘이 도장을 PDF에 찍기’로 PDF에 바로 찍으세요.</li>
      </ul>
      <h3>선명한 빨강, 사진 색 그대로, 검은색</h3>
      <p>도장은 대부분 빨간 인주로 찍어요. <b>선명한 빨강</b>은 빨간 인주만 남기고 색을 고르게 맞춰서 화면에서도 인쇄해도 같은 색으로 보여요. 도장 주변의 인쇄 글씨, 펜 선, 그림자는 함께 지워져요. 파란색이나 검은색 고무인은 빈 종이에 찍어서 <b>사진 색 그대로</b>나 검은색을 고르세요. 선명한 빨강으로 두었는데 빨간 인주가 전혀 안 보이면 알아서 사진 색 그대로 만들고, 결과 밑에 그렇게 했다고 알려 줘요.</p>
      <h3>도장이 없다면: 이름 도장 만들기</h3>
      <p>‘이름 도장 만들기’에 이름을 쓰고 원형이나 사각을 고르세요. 한글 이름은 실제 도장처럼 위에서 아래로, 오른쪽 줄부터 읽히게 놓이고, 네 글자는 두 줄로 들어가요. 두세 글자 이름은 ‘인’을 붙여 ‘홍길동인’처럼 만들 수도 있어요.</p>
      <p>다만 이 도장은 이름을 보여 주는 그림이지, 신고된 인감이 아니에요. 날인 표시만 있으면 되는 동의서·신청서·견적서 정도에 쓰고, 인감증명서를 같이 내라는 서류에는 쓰지 마세요.</p>
      <h3>회사 직인 만들기</h3>
      <p>‘회사 직인 만들기’에 회사 이름을 쓰고 끝에 붙일 글자(대표이사인·대표이사지인·지인·인)를 고르세요. (주)는 도장에 새기는 대로 ‘주식회사’로 바꿔 넣고, 띄어쓰기는 빼요. 입력칸 아래에 직인에 들어가는 글자와 글자 수가 보여요.</p>
      <p><b>사각</b>은 테두리 안을 글자로 꽉 채우고, 오른쪽 줄부터 위에서 아래로 읽혀요. 글자가 13자면 4·3·3·3자씩 네 줄이 돼요. <b>원형</b>은 바깥 둘레에 회사 이름을, 가운데 작은 원에 끝 글자를 넣어요. 글자는 20자까지 들어가요.</p>
      <p>이 직인도 회사 이름을 보여 주는 그림일 뿐, 등기소에 신고한 법인인감이 아니에요. 견적서·거래명세서처럼 받는 쪽이 직인 이미지를 받아 주는 서류에만 쓰고, 법인인감증명서를 같이 내는 계약·등기 서류에는 쓰지 마세요. 회사 직인은 회사를 대표하거나 회사가 허락한 사람만 만들어 쓰세요.</p>
      <h3>문서에 넣는 법</h3>
      <ul>
          <li><b>한글·워드:</b> PNG를 그림으로 넣고 배치를 ‘글 앞으로’로 바꾼 뒤 (인) 자리로 끌어 옮기세요. 배경이 투명해서 아래 글씨가 비쳐 보여 실제로 찍은 것처럼 보여요.</li>
          <li><b>PDF:</b> 결과 아래 ‘이 도장을 PDF에 찍기’를 누르면 <a href="/ko/sign-pdf.html">PDF 도장 넣기</a>가 이 도장을 넣을 준비가 된 상태로 열려요.</li>
          <li><b>크기:</b> 화면 속 도장이 실물 크기에 가까울수록 자연스러워요. 이름 도장은 지름 약 1.5cm, 회사 직인은 약 2~2.5cm쯤으로 맞추세요. 인감으로 신고하는 도장은 가로·세로 7mm 이상 30mm 이내예요(인감증명법 시행령 제6조).</li>
      </ul>
      <h3>도장 이미지, 어디까지 써도 될까</h3>
      <p>전자서명법 제3조는 전자서명이 전자적 형태라는 이유만으로 효력이 부인되지 않는다고 정해요. 하지만 이미지는 누구나 복사할 수 있어서, 결국 기준은 서류를 받는 쪽이 정한 방식이에요. 받는 곳이 “PDF에 도장 찍어 보내 주세요”라고 한 견적서·동의서는 대개 괜찮고, 인감증명서를 같이 내라거나 종이 원본에 직접 날인하라는 서류에는 쓰면 안 돼요. 모르겠으면 보내기 전에 먼저 물어보세요.</p>
      <p>남의 도장이나 회사 직인은 허락받은 경우에만 쓰세요. 다른 사람의 인장을 위조하거나 부정하게 쓰면 형법 제239조에 따라 처벌받을 수 있어요. 자세한 내용은 <a href="/ko/guides/pdf-stamp-seal.html">PDF에 도장·직인 넣는 법</a>에 법령 원문과 함께 정리했어요.</p>""",
    faq_title="도장 이미지 만들기",
    faq=[
        ("도장 사진의 흰 배경은 어떻게 지우나요?", "흰 종이에 찍은 도장을 바로 위에서 밝게 찍고, ‘도장 사진’에서 고른 뒤 도장 이미지 만들기를 누르세요. 종이는 투명해지고 인주 부분에 맞춰 잘린 PNG가 만들어져요."),
        ("서류 위에 찍힌 도장도 되나요?", "빨간 도장이면 돼요. 인주 색을 ‘선명한 빨강’으로 두면 빨간 인주만 남기고 검은 인쇄 글씨, 펜 선, 그림자는 지워요. 파란색·검은색 도장은 빈 종이에 찍어서 ‘사진 색 그대로’를 고르세요."),
        ("도장이 없는데 만들 수 있나요?", "‘이름 도장 만들기’에 이름을 쓰고 원형이나 사각을 고르면 이름 도장 PNG가 만들어져요. 이름을 보여 주는 그림일 뿐 신고된 인감은 아니니, 날인 표시만 필요한 서류에 쓰세요."),
        ("회사 직인도 만들 수 있나요?", "네. ‘회사 직인 만들기’에 회사 이름을 쓰고 끝 글자(대표이사인 등)와 사각·원형을 고르면 직인 PNG가 만들어져요. 신고한 법인인감은 아니니, 법인인감증명서를 같이 내는 서류에는 쓰지 마세요."),
        ("한글이나 워드 문서에 도장을 넣으려면요?", "만든 PNG를 그림으로 넣고 배치를 ‘글 앞으로’로 바꾼 뒤 (인) 자리로 옮기세요. 배경이 투명해서 아래 글씨가 비쳐 보여요. PDF라면 결과 아래 ‘이 도장을 PDF에 찍기’를 누르세요."),
        ("도장 사진이 서버로 올라가나요?", "아니요. 배경 지우기와 이름 도장·회사 직인 만들기가 모두 브라우저 안에서 이루어져서 사진이 내 기기 밖으로 나가지 않아요."),
    ],
)

KO["compress-image-to-50kb.html"] = dict(
    title="사진 50KB 줄이기 - 증명사진·이미지 용량 50KB 이하로 무료 | SlimIO",
    desc="증명사진·지원서 사진을 50KB 이하로 줄이세요. 시험 접수·채용·원서용으로 규격 맞추기까지. 회원가입 없이 무료, 브라우저에서 처리돼요.",
    keywords="사진 50KB 줄이기, 사진 용량 50KB, 증명사진 50KB, 이미지 50KB 이하, 사진 50KB 이하로, JPG 50KB 줄이기",
    short="사진 50KB 줄이기 | SlimIO",
    app_name="SlimIO 사진 50KB 줄이기",
    app_desc="사진과 이미지를 50KB 이하로 줄이는 무료 도구. 증명사진 규격에 맞추고 제한 안에서 가장 좋은 화질을 찾아요.",
    features=["사진 50KB 이하로 압축", "증명사진 · 여권사진 규격", "여러 장 한 번에", "위치정보(EXIF) 삭제", "브라우저에서 처리 (업로드 없음)"],
    h1="사진을<br /><b>50KB 이하로.</b>",
    lead="원서 사진이 “50KB 이하”여야 하나요? 사진을 넣으면 제한 안에서 가장 선명하게 맞춰 드려요.",
    ui=None,
    content="""
      <h2>사진을 50KB로 줄이는 방법</h2>
      <ul>
          <li><b>1. 사진 올리기.</b> 목표 용량은 이미 50KB로 맞춰져 있어요.</li>
          <li><b>2. 규격이 있다면 크기 고르기.</b> 크기 조절에서 증명사진·여권사진을 고르면 비율에 맞게 잘라 줘요.</li>
          <li><b>3. 사진 용량 줄이기 → 다운로드.</b> 50KB 안에서 가장 높은 화질을 찾아 저장해요.</li>
      </ul>
      <h3>50KB 제한은 어디서 만나나요?</h3>
      <p>시험 접수, 공공기관·기업 채용, 장학금·입학 원서처럼 온라인으로 제출하는 서류에서 증명사진을 20~50KB로 제한하는 경우가 있어요. 휴대폰 사진은 보통 2~5MB라서 50~100배 가까이 줄여야 해요.</p>
      <h3>잘라 낸 사진이 더 선명한 이유</h3>
      <p>같은 50KB라도 픽셀 수가 적으면 픽셀마다 더 많은 정보를 담을 수 있어요. 증명사진 크기(354×472px)는 50KB 안에 여유 있게 들어가 얼굴이 선명하게 남지만, 사진 전체를 그대로 넣으면 훨씬 작게 줄여야 해요. 얼굴과 어깨 위주로 자르거나 증명사진 규격을 먼저 고르세요.</p>
      <h3>제출 전에 확인하세요</h3>
      <ul>
          <li>형식: JPG로 두세요. 대부분의 접수 사이트가 JPG만 받아요.</li>
          <li>크기: 픽셀이나 cm 규격이 정해져 있다면 크기 조절에서 맞는 항목을 고르세요.</li>
          <li>용량: 결과 카드에 최종 용량이 나오니 제한과 비교해 보세요.</li>
      </ul>""",
    faq_title="사진 50KB 줄이기",
    faq=[
        ("원서 사진을 50KB로 줄이려면 어떻게 하나요?", "이 페이지에 사진을 올리고 사진 용량 줄이기를 누르세요. 목표는 이미 50KB예요. 증명사진·여권사진 규격도 요구한다면 크기 조절에서 먼저 골라 주세요."),
        ("50KB면 사진이 충분히 선명한가요?", "증명사진 크기라면 충분해요. 354×472px 사진은 50KB 안에서도 얼굴이 선명하게 남아요. 큰 사진은 들어갈 때까지 조금씩 줄이면서 가장 좋은 화질을 유지해요."),
        ("“20KB 이상 50KB 이하”처럼 최소 용량도 있어요.", "SlimIO는 50KB 안에서 가장 높은 화질을 찾기 때문에 대부분 20KB보다 넉넉히 커요. 결과 카드에 나온 용량을 확인해 주세요."),
        ("서명 이미지도 줄일 수 있나요?", "네. 서명 부분만 바짝 잘라서 올리면 돼요. 더 작은 용량을 요구한다면 20KB 페이지를 쓰세요."),
        ("사진이 서버로 올라가나요?", "아니요. 모든 처리가 브라우저 안에서 이루어져서 사진이 내 기기 밖으로 나가지 않아요."),
    ],
)

KO["compress-image-to-20kb.html"] = dict(
    title="사진 20KB 줄이기 - 서명·증명사진 용량 20KB 이하로 무료 | SlimIO",
    desc="서명 이미지와 사진을 20KB 이하로 줄이세요. 온라인 시험·채용 원서 제출용. 제한 안에서 가장 선명하게. 회원가입 없이 무료, 브라우저에서 처리돼요.",
    keywords="사진 20KB 줄이기, 서명 20KB, 사진 용량 20KB, 이미지 20KB 이하, 서명 이미지 용량 줄이기, JPG 20KB 줄이기",
    short="사진 20KB 줄이기 | SlimIO",
    app_name="SlimIO 사진 20KB 줄이기",
    app_desc="서명 이미지와 사진을 20KB 이하로 줄이는 무료 도구. 제한 안에서 가장 좋은 화질을 자동으로 찾아요.",
    features=["사진 · 서명 20KB 이하로 압축", "증명사진 규격 맞추기", "여러 장 한 번에", "위치정보(EXIF) 삭제", "브라우저에서 처리 (업로드 없음)"],
    h1="사진·서명을<br /><b>20KB 이하로.</b>",
    lead="사진이나 서명을 20KB 이하로 올려야 하나요? 알아볼 수 있게 선명함은 지키면서 줄여 드려요.",
    ui=None,
    content="""
      <h2>사진을 20KB로 줄이는 방법</h2>
      <ul>
          <li><b>1. 사진이나 서명 스캔 올리기.</b> 목표 용량은 이미 20KB로 맞춰져 있어요.</li>
          <li><b>2. 가능하면 먼저 자르기.</b> 사진이라면 크기 조절의 증명사진 규격이 알아서 잘라 줘요.</li>
          <li><b>3. 사진 용량 줄이기 → 다운로드.</b> 화질을 필요한 만큼만 낮추고, 그래도 크면 크기를 줄여요.</li>
      </ul>
      <h3>서명을 20KB 이하로</h3>
      <p>온라인 원서에서는 서명 스캔을 10~20KB로 요구하는 경우가 많아요. 흰 종이에 검정·진한 파랑 펜으로 서명하고, 밝은 곳에서 찍은 뒤 서명 주변만 바짝 잘라 주세요. 잘라 낸 서명은 20KB 안에 쉽게 들어가고 또렷하게 남아요.</p>
      <h3>사진을 20KB 이하로</h3>
      <p>20KB는 사진에게 아주 작은 용량이라 크기가 가장 중요해요. 증명사진 3×4cm(354×472px)를 고르면 얼굴을 충분히 알아볼 수 있어요. 휴대폰 사진 전체를 그대로 넣으면 몇백 픽셀까지 줄여야 해요.</p>
      <h3>그래도 흐릿하다면</h3>
      <ul>
          <li>제출 규정이 허용하는 만큼 배경을 더 잘라 내세요.</li>
          <li>저장 형식은 JPG로 두세요. PNG는 무손실이라 20KB 안에 잘 안 들어가요.</li>
          <li>사진은 <a href="/ko/compress-image-to-50kb.html">50KB</a>처럼 더 큰 용량이 허용되는지 확인해 보세요.</li>
      </ul>""",
    faq_title="사진 20KB 줄이기",
    faq=[
        ("서명 이미지를 20KB로 줄이려면요?", "서명 부분만 바짝 잘라서 이 페이지에 올리고 사진 용량 줄이기를 누르세요. 목표는 이미 20KB이고, 서명은 단순한 이미지라 이 용량에서도 또렷해요."),
        ("사진이 정말 20KB 안에 들어가나요?", "증명사진 크기라면 들어가요. 크기 조절에서 증명사진 3×4cm를 고르면 354×472px로 맞춘 뒤 20KB 이하로 저장해요."),
        ("왜 사진 크기(픽셀)가 작아지나요?", "화질을 낮추는 것만으로 20KB가 안 되면 들어갈 때까지 20%씩 줄여요. 먼저 잘라 두면 더 많은 디테일이 남아요."),
        ("JPG와 PNG 중 무엇이 좋나요?", "JPG를 고르세요. PNG는 모든 픽셀을 그대로 보존해서 용량이 훨씬 커서 20KB 안에 잘 안 들어가요."),
        ("파일이 서버로 올라가나요?", "아니요. 모든 처리가 브라우저 안에서 이루어져서 사진과 서명이 내 기기 밖으로 나가지 않아요."),
    ],
)

KO["compress-image-to-100kb.html"] = dict(
    title="사진 100KB 줄이기 - 이미지 용량 100KB 이하로 무료 | SlimIO",
    desc="증명사진·지원서 사진을 100KB 이하로 줄이세요. 제한 안에서 가장 선명하게 맞춰요. 증명사진 규격 맞추기까지. 회원가입 없이 무료, 브라우저에서 처리돼요.",
    keywords="사진 100KB 줄이기, 사진 용량 100KB, 증명사진 100KB, 이미지 100KB 이하, 사진 100KB 이하로, JPG 100KB 줄이기",
    short="사진 100KB 줄이기 | SlimIO",
    app_name="SlimIO 사진 100KB 줄이기",
    app_desc="사진과 이미지를 100KB 이하로 줄이는 무료 도구. 제한 안에서 가장 좋은 화질을 자동으로 찾아요.",
    features=["사진 100KB 이하로 압축", "증명사진 규격 맞추기", "여러 장 한 번에", "위치정보(EXIF) 삭제", "브라우저에서 처리 (업로드 없음)"],
    h1="사진을<br /><b>100KB 이하로.</b>",
    lead="“100KB 이하 사진만 첨부 가능”에 막혔나요? 사진을 넣으면 제한 안에서 가장 선명하게 맞춰 드려요.",
    ui=None,
    content="""
      <h2>사진을 100KB로 줄이는 방법</h2>
      <ul>
          <li><b>1. 사진 올리기.</b> 목표 용량은 이미 100KB로 맞춰져 있어요. 여러 장을 한 번에 올려도 돼요.</li>
          <li><b>2. 사진 용량 줄이기.</b> 먼저 화질을 필요한 만큼만 낮추고, 그래도 크면 크기를 조금씩 줄여서 100KB 안에 맞춰요.</li>
          <li><b>3. 다운로드.</b> 한 장씩 받거나, 전체를 ZIP으로 받으세요.</li>
      </ul>
      <h3>100KB 제한은 어디서 만나나요?</h3>
      <p>공공기관·기업 채용 사이트, 자격시험 접수, 학교 시스템, 각종 민원 신청에서 사진(특히 증명사진)을 100KB 이하로 제한하는 경우가 많아요. 휴대폰 사진은 보통 2~5MB라서 95% 이상 줄여야 해요.</p>
      <h3>증명사진은 용량과 규격을 함께</h3>
      <p>접수 사이트는 용량뿐 아니라 “3×4cm”처럼 크기도 요구하는 경우가 많아요. 크기 조절에서 <b>증명사진 3×4cm</b>를 고르고 틀을 얼굴에 맞추면 비율에 맞게 잘라 354×472px로 맞춘 뒤 100KB 안에 넣어요. 이 크기면 대부분 아주 선명하게 들어가요.</p>
      <h3>더 선명하게 만드는 팁</h3>
      <ul>
          <li>필요 없는 배경을 먼저 잘라 내면 같은 용량에서 더 선명해져요.</li>
          <li>저장 형식은 JPG로 두세요. 거의 모든 접수 사이트가 받아 줘요.</li>
          <li>위치정보(EXIF)는 자동으로 지워져서 그대로 제출해도 안전해요.</li>
      </ul>""",
    faq_title="사진 100KB 줄이기",
    faq=[
        ("사진을 100KB로 무료로 줄이려면요?", "이 페이지에 사진을 올리고 사진 용량 줄이기를 누르세요. 목표는 이미 100KB로 맞춰져 있고, 회원가입 없이 바로 받을 수 있어요."),
        ("100KB로 줄이면 사진이 흐려지나요?", "증명사진 크기라면 거의 티가 나지 않아요. 큰 휴대폰 사진은 화질부터 조절하고 필요할 때만 크기를 줄여서, 100KB 안에서 가장 선명하게 만들어요."),
        ("증명사진 규격과 100KB를 한 번에 맞출 수 있나요?", "네. 크기 조절에서 증명사진 3×4cm를 고르면 354×472px로 맞춘 뒤 100KB 이하로 저장해요."),
        ("여러 장을 한꺼번에 100KB로 줄일 수 있나요?", "네. 여러 장을 올리면 각각 100KB 이하로 줄이고, ZIP 하나로 받을 수 있어요."),
        ("사진이 서버로 올라가나요?", "아니요. 모든 처리가 브라우저 안에서 이루어져서 사진이 내 기기 밖으로 나가지 않아요."),
    ],
)

KO["compress-image-to-200kb.html"] = dict(
    title="사진 200KB 줄이기 - 이미지 용량 200KB 이하로 무료 | SlimIO",
    desc="사진·이미지를 200KB 이하로 줄이세요. 입학·장학금 서류, 온라인 신청, 메일 첨부용으로. 제한 안에서 가장 선명하게. 회원가입 없이 무료.",
    keywords="사진 200KB 줄이기, 사진 용량 200KB, 이미지 200KB 이하, 사진 200KB 이하로, JPG 200KB 줄이기",
    short="사진 200KB 줄이기 | SlimIO",
    app_name="SlimIO 사진 200KB 줄이기",
    app_desc="사진과 이미지를 200KB 이하로 줄이는 무료 도구. 제한 안에서 가장 좋은 화질을 자동으로 찾아요.",
    features=["사진 200KB 이하로 압축", "여러 장 한 번에", "위치정보(EXIF) 삭제", "브라우저에서 처리 (업로드 없음)"],
    h1="사진을<br /><b>200KB 이하로.</b>",
    lead="사진마다 “200KB 이하” 제한이 있나요? 제한 안에서 가장 선명하게 맞춰 드려요.",
    ui=None,
    content="""
      <h2>사진을 200KB로 줄이는 방법</h2>
      <ul>
          <li><b>1. 사진 올리기.</b> 목표 용량은 이미 200KB로 맞춰져 있어요.</li>
          <li><b>2. 사진 용량 줄이기.</b> 화질을 필요한 만큼만 낮추고, 그래도 크면 크기를 조금씩 줄여요.</li>
          <li><b>3. 다운로드.</b> 한 장씩 받거나, 전체를 ZIP으로 받으세요.</li>
      </ul>
      <h3>200KB 제한을 자주 만나는 곳</h3>
      <p>대학 입학·장학금 신청, 비자·회원 가입 서류, 중고거래·쇼핑몰 상품 사진은 한 장당 200KB 안팎으로 제한하는 경우가 많아요. 메일에 첨부하거나 문서에 넣기에도 알맞은 크기예요.</p>
      <h3>200KB면 어느 정도 화질일까요?</h3>
      <p>대부분의 사진은 긴 변 1600px 정도를 유지한 채 200KB 안에 들어가요. 화면으로 보거나 작게 인쇄하기에 충분하고, 상품 사진·인물 사진·스캔한 증명서 모두 잘 맞아요.</p>
      <h3>사진을 문서로 묶어야 한다면</h3>
      <p>여기서 먼저 줄인 다음 <a href="/ko/jpg-to-pdf.html">JPG → PDF</a>로 묶으면 처음부터 가벼운 PDF가 만들어져요.</p>""",
    faq_title="사진 200KB 줄이기",
    faq=[
        ("사진을 200KB로 줄이려면 어떻게 하나요?", "이 페이지에 사진을 올리고 사진 용량 줄이기를 누르세요. 목표는 이미 200KB이고, 그 안에서 가장 좋은 화질로 만들어 드려요."),
        ("줄인 사진은 몇 픽셀 정도가 되나요?", "사진마다 다르지만, 200KB면 대부분 긴 변 1600px 안팎을 유지해요."),
        ("색이 바뀌지는 않나요?", "아니요. 색은 그대로이고, 용량을 줄이려고 아주 세밀한 부분만 조금 줄어들어요."),
        ("투명 배경을 유지할 수 있나요?", "저장 형식에서 WebP를 고르세요. JPG는 투명 배경을 지원하지 않아서 흰색으로 바뀌어요."),
        ("사진이 서버로 올라가나요?", "아니요. 모든 처리가 브라우저 안에서 이루어져서 사진이 내 기기 밖으로 나가지 않아요."),
    ],
)

KO["unlock-pdf.html"] = dict(
    title="PDF 비밀번호 해제 - PDF 암호 풀기 무료, 업로드 없이 | SlimIO",
    desc="열 때 암호를 묻는 PDF, 인쇄·복사가 막힌 PDF의 잠금을 무료로 풀어요. 알고 있는 암호를 넣으면 암호 없는 같은 PDF로 저장돼요. 휴대폰·아이폰에서도 되고, 파일과 암호는 서버로 올라가지 않아요.",
    keywords="PDF 비밀번호 해제, PDF 암호 해제, PDF 비밀번호 풀기, PDF 암호 풀기, PDF 암호 제거, PDF 보안 해제, PDF 인쇄 제한 해제, PDF 비밀번호 해제 모바일, PDF 비밀번호 해제 아이폰",
    short="PDF 비밀번호 해제 | SlimIO",
    app_name="SlimIO PDF 비밀번호 해제",
    app_desc="알고 있는 암호를 넣어 PDF의 열기 암호와 인쇄·복사·편집 제한을 푸는 무료 도구. 브라우저에서 처리돼 파일과 암호가 업로드되지 않아요.",
    features=["PDF 열기 암호 해제", "인쇄·복사·편집 제한 해제", "글자·화질 그대로", "브라우저에서 처리 (업로드 없음)", "회원가입 없음"],
    h1="PDF 비밀번호 해제,<br /><b>내용은 그대로.</b>",
    lead="알고 있는 암호를 넣으면 암호 없는 같은 PDF로 저장해요. 인쇄·복사 제한도 함께 풀려요. 무료로, 설치 없이 브라우저에서 바로.",
    ui=[
        ('<a href="/unlock-pdf.html">Unlock PDF</a>', '<a href="/unlock-pdf.html">PDF 비밀번호 해제</a>'),
        ("The file and the password never leave your device — the lock is removed in your browser.", "파일과 암호는 내 기기 밖으로 나가지 않아요. 브라우저 안에서 잠금을 풀어요."),
        ('<label for="pw">Password</label>', '<label for="pw">암호</label>'),
        ('<input type="checkbox" id="showpw" /> Show password</label>', '<input type="checkbox" id="showpw" /> 암호 보이기</label>'),
        ("The open password depends on who sent the file. Check the email or text that came with it.",
         "열기 암호는 파일을 보낸 곳마다 달라요. 정부24 전자증명서는 내려받을 때 직접 정한 6자리, 홈택스 연말정산 간소화 PDF는 7자리 숫자예요. 함께 받은 문자·메일 안내를 확인하세요."),
        (">Unlock PDF</button>", ">PDF 비밀번호 해제</button>"),
        ("<span>Open password</span>", "<span>열기 암호</span>"),
        ("<span>Print, copy &amp; edit locks</span>", "<span>인쇄·복사·편집 제한</span>"),
        ("<span>File size</span>", "<span>파일 크기</span>"),
        ("This PDF has a digital signature. Unlocking rewrites the file, so a signature check will no longer show it as valid. If the place you submit to checks the signature, send the original, or download the document again without a password.",
         "전자서명이 들어 있는 PDF예요. 암호를 풀면 파일이 다시 저장돼서 서명 확인(전자증명서의 '진본' 표시 등)을 통과하지 못해요. 제출처가 진본 여부를 확인한다면 원본을 내거나, 암호를 '미설정'으로 골라 다시 내려받으세요."),
        ("↓ Download unlocked PDF", "↓ 해제된 PDF 다운로드"),
    ],
    content="""
      <h2>PDF 비밀번호 해제하는 방법</h2>
      <p>카드 명세서, 급여명세서, 정부24에서 내려받은 증명서처럼 열 때마다 암호를 묻는 PDF가 많아요. 그런데 회사·학교 제출 사이트나 합치기·압축 도구는 암호 걸린 파일을 받지 않는 경우가 많아요. 이 도구는 알고 있는 암호를 넣으면 암호 없는 사본을 만들어 줘요. 내 서류나 나에게 온 파일에 쓰는 도구예요.</p>
      <ul>
          <li><b>1. PDF 올리기.</b> 파일을 끌어다 놓거나 눌러서 고르세요. 어떤 잠금이 걸렸는지 먼저 알려 줘요.</li>
          <li><b>2. 암호 입력.</b> 파일을 열 때 넣는 암호를 입력하세요. 암호 없이 열리고 인쇄·복사만 막힌 파일은 암호가 필요 없어요.</li>
          <li><b>3. 다운로드.</b> 해제된 사본을 받으세요. 원본은 지우지 말고 함께 보관하세요.</li>
      </ul>
      <h3>어떤 암호를 넣어야 하나요?</h3>
      <p>열기 암호는 파일을 보낸 곳마다 달라서, 메일이나 문자에 어떤 번호로 열리는지 안내가 함께 오는지 먼저 확인하세요. 정부24 전자증명서는 내려받을 때 직접 정한 6자리 숫자예요. 그 숫자를 잊었다면 찾을 방법이 없어서, 암호를 '미설정'으로 골라 다시 내려받는 편이 빨라요. 홈택스 연말정산 간소화 PDF도 내려받을 때 내가 넣은 숫자 7자리이고, 잊었다면 비밀번호 없이 다시 받으면 돼요(<a href="/ko/guides/yearend-tax-pdf-password.html">연말정산 PDF 암호 푸는 법</a>).</p>
      <h3>잠금은 두 종류예요</h3>
      <p><b>열기 암호</b>는 파일을 아예 못 열게 막아요. 이 도구에 입력하는 게 이 암호예요. <b>권한 암호</b>는 파일은 열리지만 인쇄, 텍스트 복사, 편집을 막아요. 이런 파일은 합치기·서명·압축 도구에서도 거절되는 경우가 많아요. 두 가지 모두 풀 수 있고, 파일을 올리면 어떤 잠금인지 먼저 알려 줘요.</p>
      <h3>내용은 다시 그리지 않아요</h3>
      <p>암호화만 걷어 내고 페이지·글꼴·사진은 그대로 옮겨요. 그래서 글자도 그대로 선택되고, 화질도 용량도 거의 같아요. 해제한 뒤 용량을 줄이려면 <a href="/ko/">PDF 압축</a>을, 여러 서류를 하나로 내야 하면 <a href="/ko/merge.html">PDF 합치기</a>를 쓰세요.</p>
      <h3>암호를 모르면 풀 수 없어요</h3>
      <p>이 도구는 암호를 추측하거나 깨지 않아요. 암호를 모른다면 파일을 보낸 곳에 물어보세요.</p>
      <h3>'진본' 표시가 있는 전자증명서</h3>
      <p>정부24 전자증명서처럼 전자서명이 들어 있는 PDF는 원본 파일 그대로일 때만 '진본'으로 확인돼요. 암호를 풀면 파일이 다시 저장되기 때문에 서명 확인을 통과하지 못해요. 제출처가 진본 여부를 확인한다면 원본을 내거나, 처음부터 암호를 '미설정'으로 골라 다시 내려받으세요.</p>""",
    faq_title="PDF 비밀번호 해제",
    faq=[
        ("PDF 비밀번호는 어떻게 해제하나요?", "PDF를 올리고 파일을 열 때 쓰는 암호를 입력한 뒤 'PDF 비밀번호 해제'를 누르세요. 암호 없는 같은 PDF가 저장돼서 바로 제출하거나 첨부할 수 있어요."),
        ("암호를 모르는 PDF도 풀 수 있나요?", "아니요. 이 도구는 암호를 추측하거나 깨지 않아요. 파일을 보낸 곳에 물어보세요. 카드사·은행 명세서는 보통 메일이나 문자에 어떤 번호로 열리는지 적혀 있어요."),
        ("휴대폰이나 아이폰에서도 되나요?", "네. 앱 설치 없이 휴대폰 브라우저(사파리, 크롬, 삼성 인터넷)에서 바로 돼요. 받은 파일은 보통 아이폰은 '파일' 앱의 다운로드 폴더, 갤럭시는 '내 파일'의 다운로드 폴더에 저장돼요."),
        ("파일이나 암호가 서버로 올라가나요?", "아니요. 브라우저 안에서 잠금을 풀기 때문에 PDF도 암호도 서버로 보내지 않아요."),
        ("해제하면 PDF 내용이 바뀌나요?", "암호화만 없어지고 페이지·글자·사진은 그대로예요. 다만 전자서명이 있는 PDF는 서명 확인('진본' 표시)을 통과하지 못하게 돼요."),
    ],
)

KO["sign-pdf.html"] = dict(
    title="PDF 도장 넣기·서명 넣기 - 직인·이름 도장 무료 | SlimIO",
    desc="PDF에 도장·직인이나 서명을 무료로 넣으세요. 이름으로 빨간 도장을 만들거나, 도장을 찍은 사진을 올리면 배경을 지우고 원하는 자리에 넣어요. 회원가입 없이 브라우저에서 처리돼요.",
    keywords="PDF 도장 넣기, PDF 직인 넣기, PDF 서명 넣기, 이름 도장 만들기, PDF 도장 무료, PDF 전자서명, PDF 사인, 전자 도장 만들기",
    short="PDF 도장·서명 넣기 | SlimIO",
    app_name="SlimIO PDF 서명",
    app_desc="PDF에 서명과 도장을 넣는 무료 도구. 직접 그리거나 이름으로 만들거나 이미지를 올려 원하는 위치에 넣어요. 브라우저에서 처리돼 파일이 업로드되지 않아요.",
    features=["직접 그려서 서명", "이름으로 손글씨 서명 · 도장 만들기", "서명 · 도장 이미지 올리기 (흰 배경 자동 제거)", "원하는 페이지 · 위치에 배치", "브라우저에서 처리 (업로드 없음)"],
    h1="PDF 서명,<br /><b>도장까지 한 번에.</b>",
    lead="서명을 그리거나, 이름으로 만들거나, 도장 이미지를 올려서 원하는 곳에. 무료로, 설치 없이 브라우저에서 바로.",
    ui=[
        ("A photo of the page (JPG, PNG) works too. ", "서류를 찍은 사진(JPG·PNG)도 돼요. "),
        ("File never leaves your device — signing happens locally in your browser.", LOCAL_ONLY.format("서명을 넣어요")),
        ("<label>1. Create your signature</label>", "<label>1. 서명 만들기</label>"),
        ('data-mode="draw">Draw<', 'data-mode="draw">직접 그리기<'),
        ('data-mode="type">Type<', 'data-mode="type">이름 입력<'),
        ('data-mode="upload">Upload<', 'data-mode="upload">이미지 올리기<'),
        ('title="Black ink"', 'title="검은색"'),
        ('title="Blue ink"', 'title="파란색"'),
        ('id="clear">Clear<', 'id="clear">지우기<'),
        ("✍️ Tap here to sign", "✍️ 여기를 눌러 서명하기"),
        ('placeholder="Type your name"', 'placeholder="이름을 입력하세요"'),
        ('id="pickimg">Choose a signature or stamp image<', 'id="pickimg">서명 · 도장 이미지 고르기<'),
        ("Remove white background", "흰 배경 자동 제거"),
        ('id="add">+ Add signature to this page<', 'id="add">+ 이 페이지에 서명 넣기<'),
        ("✓ Your signature is ready. Choose the PDF you want to sign.", "✓ 서명이 준비됐어요. 서명할 PDF를 골라 주세요."),
        ("<label>2. Place it <span", "<label>2. 위치 정하기 <span"),
        ("← Previous page", "← 이전 페이지"),
        ("Next page →", "다음 페이지 →"),
        ("Drag to move · drag the green corner to resize · ✕ removes it.", "끌어서 옮기기 · 초록색 모서리로 크기 조절 · ✕로 삭제"),
        (">Sign &amp; download</button>", ">서명하고 다운로드</button>"),
        ("<span>Signatures</span>", "<span>서명</span>"),
    ],
    content="""
      <h2>PDF에 서명 넣는 방법</h2>
      <ul>
          <li><b>1. PDF 올리기.</b> 파일을 끌어다 놓거나 클릭해서 선택하면 첫 페이지가 미리보기로 나와요.</li>
          <li><b>2. 서명 만들기.</b> 마우스나 손가락으로 직접 그리거나, 이름을 입력해 손글씨 서명·도장을 고르거나, 서명·도장 사진을 올리세요.</li>
          <li><b>3. 배치하고 다운로드.</b> 이 페이지에 서명 넣기를 누르고 원하는 자리로 끌어 옮긴 뒤, 모서리로 크기를 맞추고 서명하고 다운로드를 누르세요.</li>
      </ul>
      <h3>PDF에 도장 넣기 (이름 도장)</h3>
      <p>도장이 없어도 괜찮아요. 이름 입력 탭에서 이름을 적고 빨간 원형 스타일을 고르면 도장이 만들어져요. 두 글자는 세로로, 세 글자 이름은 세로 한 줄로, 네 글자는 오른쪽 위부터 읽는 방식으로 배치해요.</p>
      <h3>PDF에 직인·실제 도장 넣기</h3>
      <p>흰 종이에 도장이나 회사 직인을 찍은 뒤 사진을 찍어 이미지 올리기로 넣으세요. 흰 배경을 자동으로 지워서 빨간 인영만 PDF에 들어가요. 문서 글자 위에 겹쳐 찍어도 아래 글자가 비쳐 보여요. 직인 스캔 파일(PNG·JPG)이 있다면 그대로 올려도 돼요. 한글·워드 문서에도 쓸 도장 파일이 필요하면 <a href="/ko/stamp-image.html">도장 이미지 만들기</a>에서 배경 없는 PNG로 먼저 만들 수 있어요. 손으로 쓴 서명은 <a href="/ko/signature-image.html">서명 이미지 만들기</a>에서 먼저 깨끗하게 정리할 수 있어요. 도장 사진 잘 찍는 법, 적당한 크기, 도장 이미지의 효력은 <a href="/ko/guides/pdf-stamp-seal.html">PDF에 도장·직인 넣는 법</a>에 정리했어요.</p>
      <h3>여러 페이지에 서명하기</h3>
      <p>이전 · 다음 페이지로 넘기면서 필요한 곳마다 서명을 추가하세요. 모두 한 파일에 저장돼요. 사본 표시가 필요하면 <a href="/ko/watermark.html">워터마크</a>를, 메일로 보낼 파일이라면 <a href="/ko/compress-pdf-for-email.html">메일 첨부용으로 줄이기</a>를 함께 쓰세요.</p>""",
    faq_title="PDF 서명 넣기",
    faq=[
        ("PDF에 서명을 무료로 넣으려면요?", "이 페이지에 PDF를 올리고, 서명을 그리거나 이름으로 만들거나 이미지를 올린 뒤 이 페이지에 서명 넣기를 누르세요. 원하는 자리로 옮기고 서명하고 다운로드를 누르면 돼요."),
        ("PDF에 도장을 무료로 넣을 수 있나요?", "네. 이름 입력 탭에서 이름을 적고 빨간 원형 도장 스타일을 고르면 도장이 만들어져요. 이 페이지에 서명 넣기를 누르고 원하는 자리로 옮기면 돼요."),
        ("회사 직인을 PDF에 넣으려면요?", "흰 종이에 직인을 찍어 사진을 찍거나 직인 스캔 파일을 이미지 올리기로 넣으세요. 흰 배경을 지우고 인영만 PDF에 넣어요. 파일은 서버로 올라가지 않아요."),
        ("휴대폰에서도 되나요?", "네. 손가락으로 서명을 그리고, 미리보기에서 끌어서 위치를 정할 수 있어요."),
        ("PDF가 서버로 올라가나요?", "아니요. PDF와 서명 모두 브라우저 안에서만 처리돼서 서버로 가지 않아요."),
        ("이렇게 넣은 서명도 효력이 있나요?", "일상적인 신청서, 견적서, 개인 간 계약서 등에는 서명 이미지가 흔히 쓰여요. 다만 공동인증서(옛 공인인증서)를 이용한 전자서명과는 다르니, 특정 전자서명이 필요한 서류라면 받는 곳의 요구사항을 확인하세요."),
    ],
)

SIZE_FAQ_PRIVACY = ("파일이 서버에 남나요?", "글자를 유지하는 압축 단계에서 파일을 서버로 보내지만, 압축이 끝나면 바로 삭제해요. 이미지로 바꾸는 단계는 브라우저 안에서만 처리돼요.")

KO["compress-pdf-to-50kb.html"] = dict(
    title="PDF 50KB 이하로 줄이기 - 증명서 한 장도 선명하게 무료 | SlimIO",
    desc="증명서·신분증 사본·서명한 서류 한 장을 PDF 50KB 이하로 줄이세요. 이 용량 안에서 가장 읽기 좋게 맞춰요. 회원가입 없이 무료.",
    keywords="PDF 50KB 줄이기, PDF 50KB 이하, PDF 용량 50KB, 증명서 PDF 50KB, PDF 50KB 압축",
    short="PDF 50KB 이하로 줄이기 | SlimIO",
    app_name="SlimIO PDF 50KB 압축",
    app_desc="한 장짜리 PDF를 50KB 이하로 줄이는 무료 도구. 이 용량 안에서 가장 읽기 좋은 상태로 맞춰요.",
    features=["PDF 50KB 이하로 압축", "목표 용량 자동 맞춤", "회원가입 없음"],
    h1="PDF를<br /><b>50KB 이하로.</b>",
    lead="50KB는 스캔 한 장 정도의 아주 작은 용량이에요. 그 안에서 가장 선명한 버전을 찾아 드려요.",
    content="""
      <h2>PDF를 50KB로 줄이는 방법</h2>
      <ul>
          <li><b>1. 필요한 페이지만 남기기.</b> 50KB에는 현실적으로 한 장이 들어가요. 여러 장이라면 먼저 <a href="/ko/delete-pages.html">페이지 삭제</a>로 빼 주세요.</li>
          <li><b>2. 올리고 압축하기.</b> 목표는 이미 50KB예요. 한글·워드로 만든 PDF는 그대로 들어가는 경우가 많고, 스캔은 들어가는 가장 높은 해상도로 다시 만들어요.</li>
          <li><b>3. 올리기 전에 확인.</b> 결과를 열어 증명서 번호처럼 가장 작은 글자를 확대해 보세요.</li>
      </ul>
      <h3>50KB에는 얼마나 들어가나요?</h3>
      <p>한글·워드나 웹에서 만든 한 장짜리 PDF는 원래 20~40KB인 경우가 많아요. 스캔은 달라요. 폰으로 컬러 스캔한 한 장은 1~3MB라서 20~60배 줄여야 해요. 흑백 스캔은 50KB에서도 읽을 만하지만, 컬러로 찍은 서류 사진은 눈에 띄게 흐려져요.</p>
      <h3>잘 줄어들게 스캔하는 법</h3>
      <ul>
          <li>컬러 대신 <b>흑백(회색조)</b>으로 스캔하세요. 가장 크게 줄어요.</li>
          <li>어둡고 단색인 바닥에 종이를 놓고 화면을 꽉 채워 찍으세요. 책상이나 그림자가 없게요.</li>
          <li>해상도는 150dpi면 충분해요. 300dpi는 파일만 커져요.</li>
      </ul>
      <h3>JPG로 내도 된다면</h3>
      <p>원서가 PDF 대신 이미지도 받는다면, 같은 페이지를 JPG로 내는 편이 50KB에서 더 선명한 경우가 많아요. <a href="/ko/compress-image-to-50kb.html">사진 50KB로 줄이기</a>를 쓰세요.</p>""",
    faq_title="PDF 50KB 이하로 줄이기",
    faq=[
        ("PDF를 50KB로 줄이려면 어떻게 하나요?", "이 페이지에 PDF를 넣고 압축하기를 누르세요. 목표는 이미 50KB예요. 글자를 유지하는 압축을 먼저 해 보고, 그래야만 들어갈 때만 페이지를 이미지로 바꿔요."),
        ("세 장짜리 PDF도 50KB에 들어가나요?", "컴퓨터로 만든 글자 위주 문서라면 가능해요. 스캔 세 장을 50KB에 넣으면 흐려져요. 필요 없는 페이지를 빼거나, 가능하면 따로 올리세요."),
        ("스캔한 증명서가 흐릿해졌어요.", "컬러 스캔을 50KB로 맞추려면 세밀함이 많이 줄어요. 흑백 150dpi로 다시 스캔해서 압축하면 대개 훨씬 선명해요."),
        ("“20KB 이상 50KB 이하”처럼 최소 용량도 있어요.", "50KB 안에서 가장 좋은 화질로 만들기 때문에, 원본이 아주 작지 않다면 대개 20KB보다 넉넉히 커요. 결과에 나온 용량을 확인해 주세요."),
        SIZE_FAQ_PRIVACY,
    ],
)

KO["compress-pdf-to-300kb.html"] = dict(
    title="PDF 300KB 이하로 줄이기 - 증명서·성적표 스캔 무료 압축 | SlimIO",
    desc="성적증명서·졸업증명서·경력증명서처럼 여러 장 스캔한 PDF를 300KB 이하로 줄이세요. 회원가입 없이 무료, 들어가는 가장 좋은 화질로.",
    keywords="PDF 300KB 줄이기, PDF 300KB 이하, PDF 용량 300KB, 증명서 PDF 300KB, 스캔 PDF 300KB",
    short="PDF 300KB 이하로 줄이기 | SlimIO",
    app_name="SlimIO PDF 300KB 압축",
    app_desc="여러 장 스캔한 PDF를 300KB 이하로 줄이는 무료 도구. 들어가는 가장 좋은 화질을 찾아요.",
    features=["PDF 300KB 이하로 압축", "목표 용량 자동 맞춤", "회원가입 없음"],
    h1="PDF를<br /><b>300KB 이하로.</b>",
    lead="서류마다 “300KB 이하”인가요? 스캔한 증명서를 모든 페이지가 읽히게 맞춰 드려요.",
    content="""
      <h2>PDF를 300KB로 줄이는 방법</h2>
      <ul>
          <li><b>1. 페이지 모으기.</b> 서류 하나를 파일 하나로 내야 한다면, 스캔 PDF는 <a href="/ko/merge.html">PDF 합치기</a>로, 사진은 <a href="/ko/jpg-to-pdf.html">JPG → PDF</a>로 먼저 묶으세요.</li>
          <li><b>2. 올리고 압축하기.</b> 목표는 이미 300KB예요.</li>
          <li><b>3. 다운로드하고 확인.</b> 결과에 최종 용량과 글자 선택이 가능한지가 나와요.</li>
      </ul>
      <h3>300KB 제한을 자주 만나는 곳</h3>
      <p>입학·장학금·채용 시스템은 성적증명서, 졸업증명서, 경력증명서, 자격증 사본 같은 첨부 서류를 한 파일에 300KB 이하로 제한하는 경우가 많아요. 스캔으로 치면 대략 두세 장에서 다섯 장 정도예요.</p>
      <h3>폰으로 스캔하면 왜 이렇게 클까요?</h3>
      <p>스캔 앱은 페이지마다 고해상도 컬러 사진으로 저장해서, 세 장만 스캔해도 5~10MB가 되기 쉬워요. SlimIO는 먼저 글자를 유지하는 압축을 해 보고, 그래도 300KB를 넘으면 들어가는 가장 높은 해상도로 페이지를 다시 만들어요.</p>
      <h3>서류가 여러 개라면</h3>
      <ul>
          <li>서류마다 따로 압축하세요. 그래야 각 파일이 300KB를 온전히 쓸 수 있어요.</li>
          <li>빈 뒷면은 <a href="/ko/delete-pages.html">페이지 삭제</a>로 빼세요. 빈 페이지도 한 장만큼 용량을 차지해요.</li>
          <li>옆으로 누운 스캔은 <a href="/ko/rotate.html">PDF 회전</a>으로 바로 세운 뒤 압축하세요.</li>
      </ul>""",
    faq_title="PDF 300KB 이하로 줄이기",
    faq=[
        ("PDF를 300KB로 줄이려면요?", "이 페이지에 PDF를 넣고 압축하기를 누르세요. 목표는 이미 300KB이고, 그 안에서 가장 선명하게 만들어 드려요. 회원가입은 필요 없어요."),
        ("300KB에 몇 장까지 들어가나요?", "컴퓨터로 만든 PDF는 수십 장도 들어가요. 스캔은 두 장에서 다섯 장 정도까지 또렷하게 읽혀요."),
        ("증명서 여러 개를 PDF 하나로 묶어서 300KB로 만들 수 있나요?", "네. 먼저 PDF 합치기(사진은 JPG → PDF)로 묶은 뒤 여기서 압축하세요."),
        ("빨간 직인이나 도장도 남나요?", "네. 색은 그대로 남고, 용량을 맞추려고 세밀한 부분만 조금 줄어요."),
        SIZE_FAQ_PRIVACY,
    ],
)

KO["compress-pdf-to-2mb.html"] = dict(
    title="PDF 2MB 이하로 줄이기 - 글자 선명하게 무료 압축 | SlimIO",
    desc="학교·공공기관·은행·보험 제출 시스템의 2MB 제한에 맞춰 PDF를 줄이세요. 2MB면 대부분 글자가 선명하고 검색도 돼요. 회원가입 없이 무료.",
    keywords="PDF 2MB 줄이기, PDF 2MB 이하, PDF 용량 2MB, PDF 2MB 압축, 스캔 PDF 2MB",
    short="PDF 2MB 이하로 줄이기 | SlimIO",
    app_name="SlimIO PDF 2MB 압축",
    app_desc="PDF를 2MB 이하로 줄이는 무료 도구. 대부분 글자를 선명하고 검색 가능한 상태로 유지해요.",
    features=["PDF 2MB 이하로 압축", "글자 선명하게 유지", "회원가입 없음"],
    h1="PDF를<br /><b>2MB 이하로.</b>",
    lead="업로드 제한이 2MB인가요? 대부분의 PDF는 글자가 선명하고 검색되는 그대로 들어가요.",
    content="""
      <h2>PDF를 2MB로 줄이는 방법</h2>
      <ul>
          <li><b>1. PDF 올리기.</b> 목표 용량은 2MB로 맞춰져 있어요.</li>
          <li><b>2. 압축하기.</b> 이 용량에서는 글자를 그대로 두고 큰 이미지만 줄이는 부드러운 설정을 써요.</li>
          <li><b>3. 다운로드.</b> 결과에 글자 선택이 가능한지 함께 나와요.</li>
      </ul>
      <h3>2MB 제한을 자주 만나는 곳</h3>
      <p>대학 입학·대학원 원서 시스템, 공공기관 민원·입찰 첨부, 은행·보험 서류 제출, 회사 인사 시스템은 파일당 2MB로 제한하는 경우가 많아요. 스캔 앱으로 만든 PDF, 사진이 많은 보고서, PDF로 저장한 발표 자료, 그림이 많은 논문이 주로 넘어가요.</p>
      <h3>스캔 앱 PDF는 왜 15MB나 될까요?</h3>
      <p>폰 스캔 앱은 페이지마다 원본 해상도 사진으로 저장해서 한 장에 2~4MB가 되기도 해요. SlimIO가 줄이는 건 이 사진들이고, 페이지 배치는 그대로예요. 10장짜리 스캔도 대개 글자가 읽히는 상태로 2MB 안에 들어가요.</p>
      <h3>검색되는 PDF로 남기기</h3>
      <p>심사하는 쪽은 PDF 안에서 이름이나 번호를 검색하곤 해요. 컴퓨터로 만든 문서는 2MB에서 거의 항상 글자 정보가 그대로 남아서 검색과 복사가 돼요. 페이지를 이미지로 바꿔야만 들어가는 경우에는 결과에 알려 드려요.</p>""",
    faq_title="PDF 2MB 이하로 줄이기",
    faq=[
        ("PDF를 2MB보다 작게 만들려면요?", "이 페이지에 PDF를 넣고 압축하기를 누르세요. 목표는 이미 2MB이고, 글자는 선명하게 두고 이미지만 필요한 만큼 줄여요."),
        ("2MB로 줄여도 PDF 안에서 검색이 되나요?", "컴퓨터로 만든 문서라면 거의 항상 돼요. 스캔한 페이지는 원래 이미지라서 이미지인 채로 크기만 작아져요."),
        ("폰으로 스캔한 15MB PDF도 2MB로 줄어드나요?", "대개 줄어요. 용량 대부분이 페이지마다 저장된 고해상도 사진이라 잘 줄어들어요."),
        ("PDF 여러 개를 각각 2MB로 줄일 수 있나요?", "네. 하나씩 차례로 압축하면 파일마다 2MB 목표로 맞춰요."),
        SIZE_FAQ_PRIVACY,
    ],
)

KO["compress-pdf-to-100kb.html"] = dict(
    title="PDF 100KB 이하로 줄이기 - 무료 용량 맞춤 압축 | SlimIO",
    desc="채용·공공기관 사이트 업로드용으로 PDF를 100KB 이하로 줄이세요. 제한 안에서 가장 좋은 화질을 자동으로 찾아요. 회원가입 없이 무료.",
    keywords="PDF 100KB 줄이기, PDF 100KB 이하, PDF 용량 100KB, PDF 100KB 압축, PDF 용량 줄이기 100KB",
    short="PDF 100KB 이하로 줄이기 | SlimIO",
    app_name="SlimIO PDF 100KB 압축",
    app_desc="PDF를 100KB 이하로 줄이는 무료 도구. 제한 안에서 가장 좋은 화질을 자동으로 찾아요.",
    features=["PDF 100KB 이하로 압축", "목표 용량 자동 맞춤", "회원가입 없음"],
    h1="PDF를<br /><b>100KB 이하로.</b>",
    lead="“100KB 이하만 첨부 가능”에 막혔나요? PDF를 넣으면 제한 안에서 가장 선명한 파일로 만들어 드려요.",
    content="""
      <h2>PDF를 100KB로 줄이는 방법</h2>
      <ul>
          <li><b>1. PDF 올리기.</b> 목표 용량은 이미 100KB로 맞춰져 있어요.</li>
          <li><b>2. 압축하기.</b> 먼저 글자를 유지하는 압축을 해 보고, 그래도 크면 이미지 해상도를 조금씩 낮춰 100KB 안에 맞춰요.</li>
          <li><b>3. 다운로드.</b> 100KB 안에서 가장 선명한 파일을 받으세요.</li>
      </ul>
      <h3>100KB 제한은 어디서 만나나요?</h3>
      <p>공공기관·기업 채용 사이트, 자격시험 접수, 각종 지원사업 신청 시스템에서 증명서, 신분증 사본, 자격증 스캔본을 올릴 때 파일당 100KB 제한이 자주 있어요.</p>
      <h3>100KB에 얼마나 들어갈까요?</h3>
      <p>스캔한 1~2페이지는 충분히 읽을 수 있게 들어가요. 워드나 한글에서 PDF로 저장한 문서는 원래 100KB보다 작은 경우가 많아요. 10페이지가 넘는 스캔본은 해상도를 많이 낮춰야 해서 작은 글씨가 흐려질 수 있어요.</p>
      <h3>더 선명하게 만드는 팁</h3>
      <ul>
          <li>제출할 페이지만 남기세요. <a href="/ko/delete-pages.html">페이지 삭제</a>나 <a href="/ko/split.html">PDF 나누기</a>로 먼저 줄이면 훨씬 선명해져요.</li>
          <li>스캔할 때는 컬러 대신 흑백, 150~200dpi로 하세요. 컬러 스캔은 용량을 훨씬 많이 차지해요.</li>
          <li>여백이 넓다면 스캔할 때 잘라 내세요.</li>
      </ul>""",
    faq_title="PDF 100KB 이하로 줄이기",
    faq=[
        ("PDF를 100KB로 무료로 줄일 수 있나요?", "네. 이 페이지에 PDF를 넣고 압축하기를 누르면 돼요. 목표는 이미 100KB로 맞춰져 있고, 회원가입 없이 바로 받을 수 있어요."),
        ("압축했는데도 100KB가 넘어요.", "페이지가 아주 많거나 세밀한 스캔본은 읽을 수 있는 화질로 100KB 안에 넣기 어려워요. 그럴 땐 가장 작게 만든 파일을 드려요. 필요 없는 페이지를 빼거나 파일을 나눠 올려 보세요."),
        ("100KB로 줄이면 글자가 읽히나요?", "1~2페이지라면 충분히 읽혀요. 목표 용량에 맞출 만큼만 해상도를 낮추기 때문에 짧은 문서는 선명하게 유지돼요."),
        ("압축한 뒤에도 글자를 복사할 수 있나요?", "글자를 유지하는 압축만으로 100KB가 되면 복사할 수 있어요. 이미지로 바꿔야 했다면 복사는 안 돼요. 결과 화면에서 어느 쪽인지 알려 드려요."),
        SIZE_FAQ_PRIVACY,
    ],
)

KO["compress-pdf-to-200kb.html"] = dict(
    title="PDF 200KB 이하로 줄이기 - 무료 용량 맞춤 압축 | SlimIO",
    desc="입학·장학금·지원사업 서류용으로 PDF를 200KB 이하로 줄이세요. 제한 안에서 가장 좋은 화질을 자동으로 찾아요. 회원가입 없이 무료.",
    keywords="PDF 200KB 줄이기, PDF 200KB 이하, PDF 용량 200KB, PDF 200KB 압축, PDF 용량 줄이기 200KB",
    short="PDF 200KB 이하로 줄이기 | SlimIO",
    app_name="SlimIO PDF 200KB 압축",
    app_desc="PDF를 200KB 이하로 줄이는 무료 도구. 제한 안에서 가장 좋은 화질을 자동으로 찾아요.",
    features=["PDF 200KB 이하로 압축", "목표 용량 자동 맞춤", "회원가입 없음"],
    h1="PDF를<br /><b>200KB 이하로.</b>",
    lead="서류마다 “200KB 이하” 제한이 있나요? 제한 안에서 가장 선명하게 맞춰 드려요.",
    content="""
      <h2>PDF를 200KB로 줄이는 방법</h2>
      <ul>
          <li><b>1. PDF 올리기.</b> 목표 용량은 200KB로 맞춰져 있어요. 다른 용량이 필요하면 바꿀 수 있어요.</li>
          <li><b>2. 압축하기.</b> 글자를 유지하는 압축을 먼저 하고, 필요할 때만 이미지 해상도를 낮춰요.</li>
          <li><b>3. 다운로드.</b> 200KB 안에 맞춘 파일을 받으세요.</li>
      </ul>
      <h3>200KB 제한을 자주 만나는 곳</h3>
      <p>대학·대학원 입학 원서 접수, 장학금 신청, 정부 지원사업 신청 시스템에서 졸업증명서, 성적증명서, 추천서 같은 증빙 서류를 파일당 200KB 안팎으로 제한하는 경우가 많아요.</p>
      <h3>200KB에 몇 페이지까지 들어갈까요?</h3>
      <p>스캔한 문서 2~4페이지는 편하게 읽을 수 있는 화질로 들어가요. 워드나 한글에서 PDF로 저장한 문서라면 사진이 조금 있어도 글자가 선명한 채로 들어가는 경우가 많아요.</p>
      <h3>더 선명하게 만드는 팁</h3>
      <ul>
          <li>필요한 페이지만 <a href="/ko/merge.html">합치거나</a> 필요 없는 페이지는 <a href="/ko/delete-pages.html">삭제</a>하세요.</li>
          <li>옆으로 누운 스캔본은 <a href="/ko/rotate.html">PDF 회전</a>으로 먼저 바로잡으세요.</li>
          <li>글자 위주의 서류는 흑백으로 스캔하면 훨씬 작아져요.</li>
      </ul>""",
    faq_title="PDF 200KB 이하로 줄이기",
    faq=[
        ("PDF를 200KB로 줄이려면 어떻게 하나요?", "이 페이지에 PDF를 넣고 압축하기를 누르세요. 목표는 이미 200KB이고, 그 안에 들어가는 가장 좋은 화질로 만들어 드려요."),
        ("성적증명서가 5페이지인데 200KB에 들어갈까요?", "PDF로 발급받은 파일이라면 대부분 들어가요. 5페이지 스캔본이라면 해상도를 조금 낮춰야 할 수 있지만, 200KB 안에서 가장 높은 해상도를 골라 드려요."),
        ("압축하면 내용이 바뀌나요?", "아니요. 페이지 수, 순서, 종이 크기는 그대로예요. 이미지의 세밀함만 줄어들어요."),
        ("다른 용량으로도 맞출 수 있나요?", "네. 목표 용량에서 50KB부터 25MB까지 고를 수 있어요."),
        SIZE_FAQ_PRIVACY,
    ],
)

KO["compress-pdf-to-500kb.html"] = dict(
    title="PDF 500KB 이하로 줄이기 - 이력서·지원서용 무료 압축 | SlimIO",
    desc="이력서·포트폴리오를 500KB 이하로 줄이세요. 대부분의 문서는 글자가 선명하고 검색도 그대로 돼요. 회원가입 없이 무료.",
    keywords="PDF 500KB 줄이기, PDF 500KB 이하, 이력서 PDF 용량 줄이기, PDF 용량 500KB, PDF 500KB 압축",
    short="PDF 500KB 이하로 줄이기 | SlimIO",
    app_name="SlimIO PDF 500KB 압축",
    app_desc="PDF를 500KB 이하로 줄이는 무료 도구. 대부분의 문서는 글자를 선명하게 유지해요.",
    features=["PDF 500KB 이하로 압축", "목표 용량 자동 맞춤", "회원가입 없음"],
    h1="PDF를<br /><b>500KB 이하로.</b>",
    lead="이력서 첨부가 “500KB 이하”인가요? 대부분의 문서는 글자를 선명하게 유지한 채 맞춰 드려요.",
    content="""
      <h2>PDF를 500KB로 줄이는 방법</h2>
      <ul>
          <li><b>1. PDF 올리기.</b> 목표 용량은 500KB로 맞춰져 있어요.</li>
          <li><b>2. 압축하기.</b> 글자를 유지하는 압축을 먼저 해요. 500KB라면 대부분 이 단계에서 끝나요.</li>
          <li><b>3. 다운로드.</b> 바로 올릴 수 있는 파일을 받으세요.</li>
      </ul>
      <h3>이력서와 자기소개서</h3>
      <p>채용 사이트나 회사 지원 시스템은 이력서 첨부를 500KB 안팎으로 제한하는 경우가 많아요. 사진이 들어간 이력서, 디자인 템플릿, 글꼴이 포함된 파일은 쉽게 넘어가요. 500KB면 글자를 선명하게 유지할 여유가 있어서, 채용 담당자가 내용을 검색하고 복사할 수 있어요.</p>
      <h3>잘 들어가는 문서</h3>
      <p>몇 페이지짜리 포트폴리오, 서명한 계약서, 보험금 청구 서류, 10페이지 정도의 스캔본까지는 500KB 안에 읽기 좋게 들어가요.</p>
      <h3>이력서를 검색 가능하게 유지하려면</h3>
      <ul>
          <li>스캔본이나 사진 대신, 워드·한글에서 바로 PDF로 저장한 원본으로 압축하세요.</li>
          <li>큰 배경 이미지나 페이지 전체를 채운 그림이 용량을 가장 많이 차지해요. 빼도 된다면 빼 주세요.</li>
          <li>여러 장이라면 <a href="/ko/add-page-numbers.html">페이지 번호</a>를 넣어 두면 읽는 사람이 편해요.</li>
      </ul>""",
    faq_title="PDF 500KB 이하로 줄이기",
    faq=[
        ("이력서 PDF를 500KB 이하로 줄이려면요?", "이 페이지에 PDF를 넣고 압축하기를 누르세요. 가능하면 글자를 선택할 수 있게 유지하고, 이미지만 줄여요."),
        ("압축해도 채용 담당자가 내용을 검색할 수 있나요?", "글자를 유지하는 압축으로 500KB가 되면 그대로 검색·복사돼요. 대부분의 이력서가 여기에 해당하고, 결과 화면에서 알려 드려요."),
        ("10페이지 문서도 500KB에 들어가나요?", "워드나 한글에서 만든 PDF라면 대부분 들어가요. 스캔본은 10페이지 정도까지 읽기 좋게 들어가요."),
        ("압축한 파일에 워터마크가 붙나요?", "아니요. 워터마크나 광고 문구는 전혀 붙지 않아요."),
        SIZE_FAQ_PRIVACY,
    ],
)

KO["compress-pdf-to-1mb.html"] = dict(
    title="PDF 1MB 이하로 줄이기 - 무료 용량 맞춤 압축 | SlimIO",
    desc="과제 제출, 전자결재, 신청서 첨부용으로 PDF를 1MB 이하로 줄이세요. 대부분 글자가 선명하게 유지돼요. 회원가입 없이 무료.",
    keywords="PDF 1MB 줄이기, PDF 1MB 이하, PDF 용량 1MB, PDF 1MB 압축, PDF 용량 줄이기 1MB",
    short="PDF 1MB 이하로 줄이기 | SlimIO",
    app_name="SlimIO PDF 1MB 압축",
    app_desc="PDF를 1MB 이하로 줄이는 무료 도구. 대부분의 파일은 글자를 선명하게 유지해요.",
    features=["PDF 1MB 이하로 압축", "목표 용량 자동 맞춤", "회원가입 없음"],
    h1="PDF를<br /><b>1MB 이하로.</b>",
    lead="어떤 PDF든 1MB 안으로. 대부분은 글자가 선명한 채로 맞춰져요.",
    content="""
      <h2>PDF를 1MB로 줄이는 방법</h2>
      <ul>
          <li><b>1. PDF 올리기.</b> 목표 용량은 1MB로 맞춰져 있어요.</li>
          <li><b>2. 압축하기.</b> 글자를 유지하는 압축을 먼저 하고, 그래도 크면 이미지 해상도를 낮춰요.</li>
          <li><b>3. 다운로드.</b> 1MB 안에 맞춘 파일을 받으세요.</li>
      </ul>
      <h3>1MB 제한을 자주 만나는 곳</h3>
      <p>대학 과제 제출 시스템, 회사 전자결재·그룹웨어 첨부, 각종 온라인 신청서, 고객센터 문의 양식은 첨부 파일을 1MB로 제한하는 경우가 많아요. 사진이 많은 보고서나 PDF로 저장한 발표 자료가 주로 넘어가요.</p>
      <h3>어떻게 달라지나요?</h3>
      <p>글자 위주의 문서와 보고서는 대부분 글자가 선명한 채로 1MB 안에 들어가요. 전체 화면 사진이 많은 발표 자료는 이미지로 바꿔야 할 수 있지만, 그래도 1MB 안에서 가장 높은 해상도로 맞춰요.</p>
      <h3>그래도 크다면</h3>
      <ul>
          <li>긴 파일은 <a href="/ko/split.html">PDF 나누기</a>로 나눠서 따로 올리세요.</li>
          <li>부록이나 빈 페이지는 <a href="/ko/delete-pages.html">페이지 삭제</a>로 빼세요.</li>
          <li>화질을 직접 정하고 싶다면 <a href="/ko/">PDF 용량 줄이기</a>에서 설정을 바꿔 보세요.</li>
      </ul>""",
    faq_title="PDF 1MB 이하로 줄이기",
    faq=[
        ("PDF를 1MB보다 작게 만들려면요?", "이 페이지에 PDF를 넣고 압축하기를 누르세요. 목표는 이미 1MB이고, 그 안에서 가장 좋은 화질로 만들어 드려요."),
        ("발표 자료의 도표와 글자가 선명하게 남나요?", "1MB라면 도표와 글자는 대부분 선명하게 남아요. 크게 줄어드는 건 사진이에요."),
        ("30MB짜리 PDF도 1MB로 줄어드나요?", "용량 대부분이 사진이라면 대개 가능해요. 아주 긴 문서는 세밀함이 떨어질 수 있으니 나눠서 올리는 것도 방법이에요."),
        ("일반 PDF 압축과 뭐가 다른가요?", "일반 압축은 화질을 직접 고르는 방식이고, 이 페이지는 목표 용량을 정하면 그 안에 맞는 설정을 알아서 찾아 줘요."),
        SIZE_FAQ_PRIVACY,
    ],
)

KO["compress-pdf-for-email.html"] = dict(
    title="메일 첨부용 PDF 용량 줄이기 - 네이버·지메일 첨부 한도 | SlimIO",
    desc="PDF가 커서 메일 첨부가 안 되나요? 네이버 메일 10MB, 지메일·다음 메일 25MB 기준에 맞게 PDF 용량을 줄이세요. 회원가입 없이 무료.",
    keywords="메일 첨부 PDF 용량 줄이기, PDF 메일 첨부 용량, 네이버 메일 첨부 용량, 지메일 첨부 용량, PDF 용량 줄이기 메일",
    short="메일 첨부용 PDF 용량 줄이기 | SlimIO",
    app_name="SlimIO 메일 첨부용 PDF 압축",
    app_desc="메일 첨부 한도에 맞게 PDF 용량을 줄이는 무료 도구. 제한 안에서 가장 좋은 화질을 자동으로 찾아요.",
    features=["메일 첨부 한도에 맞춰 압축", "목표 용량 자동 맞춤", "회원가입 없음"],
    h1="PDF가 커서<br /><b>메일로 못 보낼 때.</b>",
    lead="네이버 메일, 지메일, 회사 메일 첨부 한도에 맞게 PDF를 줄여요. 화질은 최대한 그대로.",
    content="""
      <h2>메일로 보낼 PDF 줄이는 방법</h2>
      <ul>
          <li><b>1. PDF 올리기.</b> 목표 용량은 10MB로 맞춰져 있어요. 대부분의 메일에서 일반 첨부로 보낼 수 있는 크기예요.</li>
          <li><b>2. 한도 고르기.</b> 보낼 곳의 한도를 안다면 아래 표를 보고 목표 용량을 바꾼 뒤 압축하세요.</li>
          <li><b>3. 다운로드해서 첨부하세요.</b></li>
      </ul>
      <h3>메일 서비스별 첨부 한도</h3>
      <ul>
          <li><b>네이버 메일:</b> 일반 첨부는 합쳐서 10MB까지예요. 넘는 파일은 ‘대용량 첨부’로 바뀌고, 대용량 첨부는 30일 동안 100번까지만 받을 수 있어요.</li>
          <li><b>다음·카카오메일:</b> 25MB까지 일반 첨부, 넘으면 대용량 첨부(30일 동안 100번)로 바뀌어요.</li>
          <li><b>지메일:</b> 25MB까지 첨부할 수 있어요. 넘으면 파일 대신 구글 드라이브 링크가 들어가요.</li>
          <li><b>회사 메일:</b> 회사가 정한 한도를 따라요. 마이크로소프트 365(회사용 아웃룩)는 기본 보내기 35MB·받기 36MB이고 관리자가 바꿀 수 있어요. 받는 쪽 서버의 한도도 함께 적용돼요.</li>
      </ul>
      <p>서비스별 한도와 카카오톡 전송 용량, 36MB 서류 PDF를 줄여 본 실험은 <a href="/ko/guides/mail-attachment-size-limit.html">메일·카톡 첨부 용량 제한 총정리</a>에 정리했어요.</p>
      <h3>한도보다 작은데도 반송된다면</h3>
      <p>첨부 파일은 보낼 때 인코딩되면서 크기가 커져요. 6.04MB PDF를 첨부한 메일 파일을 재 보니 8.16MB(약 1.35배)였어요. 네이버 메일도 한 통에 40MB까지 받지만 실제로는 약 30MB 첨부까지 받을 수 있다고 안내해요. 받는 사람의 메일 환경을 모른다면 10MB 이하로 줄이는 게 안전해요.</p>
      <h3>여러 파일을 보내야 한다면</h3>
      <p><a href="/ko/merge.html">PDF 합치기</a>로 먼저 하나로 묶은 다음 한 번에 압축하세요. 그래도 한 통에 다 들어가지 않으면 <a href="/ko/split.html">PDF 나누기</a>로 나눠 여러 통으로 보내세요.</p>""",
    faq_title="메일 첨부용 PDF 용량 줄이기",
    faq=[
        ("메일로 보낼 수 있게 PDF를 줄이려면요?", "이 페이지에 PDF를 넣고 압축하기를 누르세요. 기본 목표인 10MB는 대부분의 메일에서 일반 첨부로 보낼 수 있어요."),
        ("네이버 메일은 몇 MB까지 일반 첨부로 보낼 수 있나요?", "일반 첨부는 합쳐서 10MB까지예요. 넘는 파일은 대용량 첨부로 바뀌고, 30일 동안 100번까지만 받을 수 있어요. 오래 보관해야 하는 서류라면 10MB 이하로 줄여서 일반 첨부로 보내세요."),
        ("지메일 첨부 한도는 얼마인가요?", "25MB까지예요. 넘으면 지메일이 파일을 구글 드라이브 링크로 바꿔 넣어요. 파일 자체를 보내려면 25MB 아래로, 받는 쪽 서버까지 생각하면 10MB 이하로 줄이는 게 좋아요."),
        ("받는 사람이 보는 화질이 떨어지나요?", "한도 안에서 가장 선명하게 남겨요. 서류 사진 10장으로 만든 35.96MB PDF를 10MB 이하로 줄이니 6.04MB였고, 사진은 300dpi로 남아 원본과 거의 구분되지 않았어요. 글자로 된 문서는 글자가 그대로 선명해요."),
        ("올릴 수 있는 파일 크기에 제한이 있나요?", "50MB까지는 서버에서 글자를 유지하며 압축해요. 그보다 큰 파일은 브라우저 안에서 압축해요."),
    ],
)

# --- helpers -----------------------------------------------------------------
def sub1(pattern, repl, s, what):
    out, n = re.subn(pattern, repl, s, count=1, flags=re.S)
    if n != 1:
        sys.exit(f"[{what}] pattern not found: {pattern[:70]}")
    return out


def faq_html(title, faq):
    items = "\n".join(
        f"      <details{' open' if i == 0 else ''}>\n          <summary>{html.escape(q)}</summary>\n          <p>{html.escape(a)}</p>\n      </details>"
        for i, (q, a) in enumerate(faq))
    return f'<section class="faq">\n      <h2>{html.escape(title)} — 자주 묻는 질문</h2>\n{items}\n</section>'


def faq_ld(faq):
    return {"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [
        {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in faq]}


def ld_script(obj):
    return '<script type="application/ld+json">\n' + json.dumps(obj, ensure_ascii=False, indent=6) + "\n</script>"


def set_meta(s, d, page):
    url = SITE + ko_path(page)
    s = s.replace('<html lang="en">', '<html lang="ko">')
    s = sub1(r"<title>.*?</title>", f"<title>{html.escape(d['title'])}</title>", s, page)
    for attr, key, val in [("name", "description", d["desc"]), ("name", "keywords", d["keywords"]),
                           ("property", "og:title", d["title"]), ("property", "og:description", d["desc"]),
                           ("name", "twitter:title", d["short"]), ("name", "twitter:description", d["desc"]),
                           ("property", "og:url", url), ("property", "og:locale", "ko_KR")]:
        s = sub1(rf'(<meta {attr}="{re.escape(key)}" content=")[^"]*(")', lambda m: m.group(1) + html.escape(val, quote=True) + m.group(2), s, f"{page} {key}")
    s = sub1(r'(<link rel="canonical" href=")[^"]*(")', lambda m: m.group(1) + url + m.group(2), s, page)
    # the English card says "Compress PDF"; Korean pages get the Korean one (KakaoTalk and Naver link previews)
    s = s.replace(f'content="{SITE}/og-cover.png"', f'content="{SITE}/og-cover-ko.jpg"')
    return s


def set_ld(s, d, page):
    add_faq = '"FAQPage"' not in s   # some English pages have no FAQ; the Korean ones all do
    def fix(m):
        obj = json.loads(m.group(1))
        if obj.get("@type") == "WebApplication":
            obj.update(name=d["app_name"], url=SITE + ko_path(page), description=d["app_desc"],
                       featureList=d["features"], inLanguage="ko", browserRequirements="최신 웹 브라우저")
            if isinstance(obj.get("offers"), dict): obj["offers"]["priceCurrency"] = "KRW"   # free, priced in won
            out = ld_script(obj)
            if add_faq:
                out += "\n" + ld_script(faq_ld(d["faq"]))
            return out
        if obj.get("@type") == "FAQPage":
            return ld_script(faq_ld(d["faq"]))
        return m.group(0)
    return re.sub(r'<script type="application/ld\+json">\s*(.*?)\s*</script>', fix, s, flags=re.S)


def rewrite_links(s):
    def fix(m):
        target = m.group(2)
        path, _, frag = target.partition("#")
        if path in ("", "/") and target.startswith("/"):
            return f'{m.group(1)}/ko/{("#" + frag) if frag else ""}"'
        if path.startswith("/") and (path[1:] in PAGES or path[1:] in INFO_PAGES):
            return f'{m.group(1)}/ko{target}"'
        return m.group(0)
    return re.sub(r'(href=")(/[^"]*)"', fix, s)


def lang_links(s, page, lang):
    """hreflang alternates + a visible switch, on both versions. Idempotent."""
    s = re.sub(r'\n<link rel="alternate" hreflang="[^"]+" href="[^"]+" />', "", s)
    if en_path(page) not in NOINDEX and ko_path(page) not in NOINDEX:   # hreflang only between pages in search
        alt = (f'\n<link rel="alternate" hreflang="en" href="{SITE}{en_path(page)}" />'
               f'\n<link rel="alternate" hreflang="ko" href="{SITE}{ko_path(page)}" />'
               f'\n<link rel="alternate" hreflang="x-default" href="{SITE}{en_path(page)}" />')
        s = sub1(r'(<link rel="canonical" href="[^"]*" />)', lambda m: m.group(1) + alt, s, f"{page} canonical")
    s = set_robots(s, en_path(page) if lang == "en" else ko_path(page))
    s = re.sub(r'\n\s*<a [^>]*class="lang-switch"[^>]*>.*?</a>', "", s)
    s = re.sub(r'\n\s*<div class="lang-foot">.*?</div>', "", s)
    other, label, code, flag = (ko_path(page), "한국어", "ko", "kr") if lang == "en" else (en_path(page), "English", "en", "us")
    link = (f'<a href="{other}" hreflang="{code}" lang="{code}" class="lang-switch">'
            f'<img src="/img/flag-{flag}.svg" alt="" width="20" height="14" style="vertical-align:-2px;border-radius:2px;margin-right:6px" />{label}</a>')
    s = sub1(r'(<div class="nav-links">.*?)(\n\s*</div>)', lambda m: m.group(1) + "\n              " + link + m.group(2), s, f"{page} nav")
    s = sub1(r'(<div class="foot">.*?)(\n\s*</div>\n\s*</footer>)', lambda m: m.group(1) + f'\n              <div class="lang-foot">{link}</div>' + m.group(2), s, f"{page} footer")
    return s


# Korean visitors come for photos: in the 30 days to 2026-11-17 the ID photo tool had 57% of all tool
# uses and photo tools about 85%, PDF tools about 10%. The home page stays the PDF compressor (its title
# and ranking), but a card between the hero and the PDF tool sends photo visitors on, and the photo
# tools lead the tool grid. Clicks are Umami `home-photo`.
PHOTO_PICK = """
        <a class="photo-pick" href="/compress-id-photo.html" data-umami-event="home-photo" data-umami-event-to="id-photo">
            <span class="pp-ico" aria-hidden="true">🪪</span>
            <span class="pp-txt"><b>증명사진·사진 용량 맞추기를 찾으세요?</b><small>여권·운전면허·주민등록증·큐넷·공무원 규격으로 자르고 KB까지 맞춰요</small></span>
            <span class="pp-go" aria-hidden="true">→</span>
        </a>
        <p class="photo-more">사진 용량만: <a href="/compress-image-to-50kb.html" data-umami-event="home-photo" data-umami-event-to="50kb">50KB</a> · <a href="/compress-image-to-100kb.html" data-umami-event="home-photo" data-umami-event-to="100kb">100KB</a> · <a href="/compress-image-to-200kb.html" data-umami-event="home-photo" data-umami-event-to="200kb">200KB</a> · <a href="/us-visa-photo.html" data-umami-event="home-photo" data-umami-event-to="us-visa">미국 비자 사진</a> · <a href="/signature-image.html" data-umami-event="home-photo" data-umami-event-to="signature">서명 이미지</a></p>"""
PHOTO_FIRST = ["/compress-id-photo.html", "/compress-image.html", "/us-visa-photo.html", "/signature-image.html", "/stamp-image.html", "/heic-to-jpg.html"]


def photo_first(s):
    """Move the photo tool cards to the front of the home tool grid."""
    m = re.search(r'(<div class="tools-grid">)(.*?)(\n\s*</div>)', s, re.S)
    cards = re.findall(r'\n\s*<a class="toolcard" href="([^"]+)">.*?</a>', m.group(2))
    lines = re.findall(r'\n\s*<a class="toolcard" href="[^"]+">.*?</a>', m.group(2))
    assert "".join(lines) == m.group(2), "home tool grid has something other than tool cards"
    missing = [h for h in PHOTO_FIRST if h not in cards]
    assert not missing, f"no home tool card for {missing}"
    order = sorted(range(len(lines)), key=lambda i: (PHOTO_FIRST.index(cards[i]) if cards[i] in PHOTO_FIRST else len(PHOTO_FIRST), i))
    return s[:m.start(2)] + "".join(lines[i] for i in order) + s[m.end(2):]


INDEX_EXTRA_CSS = """
    .photo-pick { display: flex; align-items: center; gap: 14px; max-width: 620px; margin: 0 auto 14px; padding: 16px 20px;
        background: var(--card); border: 1.5px solid var(--accent); border-radius: 16px; color: var(--text); text-align: left; }
    .photo-pick:hover { background: #15202b; }
    .photo-pick .pp-ico { font-size: 30px; line-height: 1; }
    .photo-pick .pp-txt { flex: 1; display: flex; flex-direction: column; gap: 4px; }
    .photo-pick b { font-size: 17px; }
    .photo-pick small { color: var(--muted); font-size: 13.5px; line-height: 1.45; }
    .photo-pick .pp-go { color: var(--accent); font-size: 22px; font-weight: 700; }
    .photo-more { max-width: 620px; margin: 0 auto 18px; text-align: center; font-size: 13.5px; color: var(--muted); }
    .photo-more a { color: var(--accent); }
    @media (max-width: 640px) { .photo-pick { padding: 14px 16px; gap: 12px; } .photo-pick b { font-size: 16px; } }
    body { word-break: keep-all; overflow-wrap: break-word; }
    .content { max-width: 760px; margin: 0 auto; padding: 10px 20px 0; }
    .content h2 { font-size: 24px; margin: 36px 0 10px; }
    .content h3 { font-size: 18px; margin: 22px 0 8px; color: var(--text); }
    .content p, .content ul { color: var(--muted); font-size: 15px; margin: 10px 0; }
    .content ul { margin-left: 20px; }
    .content li { margin: 6px 0; }
    .content a { color: var(--accent); text-decoration: underline; text-underline-offset: 2px; }
    .faq { max-width: 760px; margin: 0 auto; padding: 36px 20px 0; }
    .faq h2 { font-size: 24px; margin-bottom: 18px; }
    .faq details { border: 1px solid var(--line); border-radius: 12px; margin: 10px 0; background: var(--card); padding: 14px 18px; }
    .faq summary { cursor: pointer; font-weight: 600; font-size: 15px; list-style: none; }
    .faq summary::-webkit-details-marker { display: none; }
    .faq summary::after { content: "+"; float: right; color: var(--accent); }
    .faq details[open] summary::after { content: "−"; }
    .faq p { color: var(--muted); font-size: 14px; margin: 10px 0 0; }
"""

ALLOWED_EN = {"PDF", "PDFs", "GIF", "ETA", "OCI", "HSK", "JLPT", "ITQ", "GTQ", "KPC", "kbyte", "DS", "IBPS", "SBI", "jpg", "UPSC", "SSC", "RRB", "NEET", "NTA", "UGC", "NET", "JPEG", "mm", "cm", "px", "JPG", "PNG", "WebP", "ZIP", "KB", "MB", "GB", "SlimIO", "Ghostscript", "dpi", "pt",
              "Page", "of", "English", "OO", "Pro", "SNS", "EXIF", "HEIC", "HEIF", "GPS", "cm", "px", "iOS", "AirDrop", "USB", "COPY"}


def leftover_english(s):
    body = re.sub(r"<script.*?</script>|<style.*?</style>|<!--.*?-->", " ", s, flags=re.S)
    found = []
    for m in re.finditer(r">([^<>]+)<", body):
        for w in re.findall(r"[A-Za-z]{2,}", m.group(1)):
            if w not in ALLOWED_EN:
                found.append((w, m.group(1).strip()[:60]))
    for m in re.finditer(r'(?:title|placeholder|alt|aria-label)="([^"]*[A-Za-z]{3,}[^"]*)"', body):
        if any(w not in ALLOWED_EN for w in re.findall(r"[A-Za-z]{3,}", m.group(1))):
            found.append(("attr", m.group(1)))
    return found


# Light/dark A/B test (HANDOFF 2-96): half of the visitors get the light theme (theme-light.css,
# built by tools/gen_theme_light.py), kept per browser in localStorage. lib.js tags every Umami
# event with data-ab and sends "ab-view" once per page view, so the two halves can be compared.
# ?theme=light|dark shows one theme without saving it (for checking the page).
AB_THEME_PAGES = ["compress-id-photo.html"]
AB_THEME_HEAD = """
<link rel="stylesheet" href="/theme-light.css?v=0" />
<script>
(function () {
   var h = document.documentElement, v, q = location.search.match(/[?&]theme=(light|dark)\\b/);
   try {
      v = q ? q[1] : localStorage.getItem("slimio.ab-theme");
      if (!q && v !== "light" && v !== "dark") localStorage.setItem("slimio.ab-theme", v = Math.random() < 0.5 ? "light" : "dark");
   } catch (e) {}
   if (v !== "light" && v !== "dark") v = Math.random() < 0.5 ? "light" : "dark";
   h.setAttribute("data-ab", "theme-" + v);
   if (v === "light") {
      h.classList.add("theme-light");
      var t = document.querySelector('meta[name="theme-color"]');
      if (t) t.setAttribute("content", "#f5f7fa");
   }
})();
</script>"""


# ID photo 'complete pack' demand test (HANDOFF 2-118, owner 2026-12-17): Korean page only. The script shows
# an offer card after the first download and a waitlist dialog (public/js/id-pack.js); it checks the path itself.
PACK_PAGES = ["compress-id-photo.html"]
PACK_SCRIPT = '\n<script defer src="/js/id-pack.js?v=0"></script>'


def build(page):
    d = KO[page]
    s = open(os.path.join(ROOT, page)).read()
    s = set_meta(s, d, page)
    s = set_ld(s, d, page)
    if page in AB_THEME_PAGES:
        s = sub1(r'(<link rel="stylesheet" href="/style\.css\?v=[a-z0-9]+" />)', lambda m: m.group(1) + AB_THEME_HEAD, s, f"{page} theme A/B")
    if page in PACK_PAGES:
        s = sub1(r'(<script defer src="/lib\.js\?v=[a-z0-9]+"></script>)', lambda m: m.group(1) + PACK_SCRIPT, s, f"{page} id pack")
    s = sub1(r'(<div class="hero">\s*<h1>).*?(</h1>\s*<p>).*?(</p>)', lambda m: m.group(1) + d["h1"] + m.group(2) + d["lead"] + m.group(3), s, f"{page} hero")
    image_page = page.startswith("compress-image") or page in ("compress-id-photo.html", "us-visa-photo.html")   # built from compress-image.html
    ui = (d.get("ui") or (KO["compress-image.html"]["ui"] if image_page else [])) + d.get("ui_extra", []) + (SIZE_UI if page in SIZE_PAGES else [])
    for en, ko in ui:
        if en not in s:
            sys.exit(f"[{page}] UI text not found (English page changed?): {en!r}")
        s = s.replace(en, ko)
    for v in d.get("drop_options", []):
        s = sub1(rf'\n\s*<option value="{re.escape(v)}">[^<]*</option>', "", s, f"{page} option {v}")
    if page in SIZE_PAGES or image_page:
        s = re.sub(r">Under (\d+(?:KB|MB))<", r">\1 이하<", s)
    for en, ko in COMMON:
        s = s.replace(en, ko)
    block = f'<div class="content">{d["content"]}\n</div>\n\n{faq_html(d["faq_title"], d["faq"])}'
    if page == "index.html":
        s = sub1(r"(\n\s*<!-- pricing -->)", lambda m: "\n" + block + "\n" + m.group(1), s, "index content")
        s = sub1(r"(<style>)", lambda m: m.group(1) + INDEX_EXTRA_CSS, s, "index css")
        s = sub1(r'(\n\s*<div class="tool">)', lambda m: PHOTO_PICK + "\n" + m.group(1), s, "index photo card")
        s = photo_first(s)
        # Korean-only tool, so it has no English card to translate: added after the last card
        s = sub1(r'(<a class="toolcard" href="/unlock-pdf\.html">.*?</a>)',   # links become /ko/ later (rewrite_links)
                 lambda m: m.group(1) + '\n                  <a class="toolcard" href="/ko/neis-byte-counter.html"><div class="ico">📝</div><h3>나이스 바이트 계산기</h3><p>생기부 글자수, 2026 기재요령 기준</p></a>',
                 s, "index NEIS card")
    elif '<section class="faq">' in s:
        s = sub1(r'<div class="content">.*?</div>\s*<section class="faq">.*?</section>', lambda m: block, s, f"{page} content")
    else:
        s = sub1(r'<div class="content">.*?</div>', lambda m: block, s, f"{page} content")
    s = rewrite_links(s)
    s = sub1(r'(<script defer src="/lib\.js\?v=[a-z0-9]+"></script>)', lambda m: '<script defer src="/i18n/ko.js?v=0"></script>\n' + m.group(1), s, f"{page} lib.js")
    s = lang_links(s, page, "ko")
    left = leftover_english(s)
    if left:
        for w, ctx in left:
            print(f"  [{page}] untranslated: {w!r} in {ctx!r}")
        sys.exit(f"[{page}] has untranslated text")
    os.makedirs(os.path.join(ROOT, "ko"), exist_ok=True)
    open(os.path.join(ROOT, "ko", page), "w").write(s)


def guide_urls():
    """Guides built by gen_guides.py (one language each; the hubs are /guides/ and /ko/guides/)."""
    out = []
    for d, base in (("guides", "/guides/"), ("ko/guides", "/ko/guides/")):
        for f in sorted(glob.glob(os.path.join(ROOT, d, "*.html"))):
            name = os.path.basename(f)
            out.append(base if name == "index.html" else base + name)
    return out


def write_sitemap():
    urls = [en_path(p) for p in PAGES + INFO_PAGES + EN_ONLY] + [ko_path(p) for p in PAGES + INFO_PAGES + KO_ONLY] + guide_urls()
    urls = [u for u in urls if u not in NOINDEX]
    mod = lastmod.dates(urls, TODAY)
    body = "".join(f"""       <url>
           <loc>{SITE}{u}</loc>
           <lastmod>{mod[u]}</lastmod>
           <changefreq>weekly</changefreq>
           <priority>{'1.0' if u in ('/', '/ko/') else '0.8' if 'compress-pdf-' in u else '0.9'}</priority>
       </url>
""" for u in urls)
    open(os.path.join(ROOT, "sitemap.xml"), "w").write(
        '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + body + "</urlset>\n")


COMMON += gen_related.ko_pairs()

if __name__ == "__main__":
    gen_related.run()
    gen_guide_links.prepare()
    gen_measured.prepare()
    missing = [p for p in PAGES if p not in KO]
    if missing:
        sys.exit(f"no Korean text for: {missing}")
    for p in PAGES:
        build(p)
        en_file = os.path.join(ROOT, p)
        en_html = lang_links(open(en_file).read(), p, "en")   # read fully before reopening for write
        open(en_file, "w").write(en_html)
        print("ok", ko_path(p))
    for p in INFO_PAGES:
        for path, lang in ((os.path.join(ROOT, p), "en"), (os.path.join(ROOT, "ko", p), "ko")):
            html_ = lang_links(open(path).read(), p, lang)
            open(path, "w").write(html_)
    for p in EN_ONLY:   # no Korean pair, so lang_links never sees them
        path = os.path.join(ROOT, p)
        html_ = set_robots(open(path).read(), en_path(p))
        open(path, "w").write(html_)
    gen_guide_links.fill()
    gen_guide_tools.fill()
    gen_measured.fill()
    write_sitemap()
    print(f"sitemap: {open(os.path.join(ROOT, 'sitemap.xml')).read().count('<loc>')} URLs")
