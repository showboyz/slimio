// 증명사진 '완성 팩' 수요 테스트 (HANDOFF 2-118, 2-120; 사장님 2026-12-17 승인, 4,900원·파일만).
// 결제는 없고 관심만 잰다. /ko/compress-id-photo.html에서만, 결과(다운로드 버튼)가 처음 나올 때 결과 상자 바로 아래에
// 카드 한 장을 세션당 한 번 보여 준다. 다운로드 버튼이 위에 그대로 있고, 막지도 늦추지도 않는다.
// 12/17 오후 바꿈(사장님 피드백 '숨겨진 느낌', Muse 전달): 다운로드를 누른 뒤가 아니라 결과와 함께 띄우고,
// 비포·애프터 샘플(소라, AI)과 범위 문구를 넣었다. 바꾸는 것: 배경·의상(셔츠·정장 상의·원래 옷 중 선택)·밝기/피부톤.
// 안 바꾸는 것: 얼굴 모양·헤어스타일. 여권·신분증용은 제외(반려 우려), 접수 보장 문구는 쓰지 않는다.
// 카드의 [완성 팩 보기] → 사전신청 창: '아직 준비 중' 안내, 용도 1문항, 이메일(선택). 가짜 결제 화면 없음.
// Umami: pack-offer-view(카드가 절반 이상 화면에 보였을 때 한 번 = 분모) · pack-offer-click · pack-waitlist.
// 모두 price·preset(도구에서 고른 규격), pack-waitlist엔 use(용도)와 email(yes/no/failed).
// 이메일 주소는 Umami로 보내지 않고 /api/waitlist(server.cjs)에만.
// 12/22 사장님 '추천한대로 진행해줘': 노출이 너무 적어(3일 32회) 같은 사진 도구가 붙은 취업·시험용 가이드 14쪽에도 띄운다.
// 여권·비자·신분증·운전면허·병무청 가이드는 카드 문구('여권·신분증용 제외')와 맞지 않아 넣지 않는다.
// Umami 이벤트엔 페이지 주소가 같이 남아서, 메인 페이지(compress-id-photo)와 가이드는 판정 때 따로 볼 수 있다.
(() => {
   const GUIDES = ["resume-photo-size", "exam-application-photo-size", "civil-service-exam-photo", "computer-certificate-photo-size",
      "korean-history-exam-photo", "kuksiwon-photo", "language-test-photo", "hsk-photo", "jlpt-photo", "qnet-photo",
      "police-fire-exam-photo", "social-worker-license-photo", "university-application-photo", "half-size-photo"];
   const page = location.pathname.replace(/\.html$/, "");
   const here = page === "/ko/compress-id-photo" || GUIDES.some((g) => page === "/ko/guides/" + g);
   // SlimIO (lib.js) is a top-level const: shared between scripts, but not a property of window
   if (typeof SlimIO === "undefined" || SlimIO.lang !== "ko" || !here) return;
   const PRICE = 4900, KEY = "slimio.idpack";
   // 12/30 (HANDOFF 2-123 ③(바)): '여권·신분증' stays as an answer (it measures that demand) but says it isn't in this pack,
   // like the card does; the value sent to Umami is still "id"
   const USES = [["job", "취업·이력서"], ["exam", "시험 접수"], ["id", "여권·신분증", "이번 팩 제외"], ["etc", "기타"]];
   let shownHere = false;
   const shownBefore = () => { try { return sessionStorage.getItem(KEY) === "shown"; } catch (e) { return false; } };
   const preset = () => { const r = document.getElementById("resize"); return r ? r.value : ""; };
   const props = (more) => Object.assign({ price: PRICE, preset: preset() }, more);

   function card() {
      const box = document.createElement("div");
      box.className = "pack-offer";
      box.id = "packoffer";
      box.setAttribute("role", "region");
      box.setAttribute("aria-label", "증명사진 완성 팩");
      // 비포·애프터 샘플(소라, AI 모델, Muse 전달 2026-12-17): 실제 고객 사진이 아니라서 'AI 샘플 이미지'를 작게 표시한다.
      // 원본 그림의 글자 라벨은 잘라 내고 HTML 라벨을 얹었다(휴대폰에서도 또렷하게). 카드가 뜰 때만 불러온다.
      // 샘플을 바꾸면 ?v=도 바꾼다(이미지는 하루 캐시, Cloudflare 포함). 12/18 오후 최종: 앞머리는 빗질만 단정하게(중간 수준).
      box.innerHTML = `
         <figure class="pack-ba">
            <img src="/img/pack/sora-before-after.webp?v=1218c" width="840" height="520" alt="셀카 원본과 완성본 비교: 배경은 흰색, 옷은 셔츠로 바뀌고 얼굴은 그대로" decoding="async" />
            <span class="pack-tag pack-before">셀카 원본</span>
            <span class="pack-tag pack-after">완성본</span>
            <figcaption class="pack-ai">AI 샘플 이미지</figcaption>
         </figure>
         <div class="pack-tx">
            <div class="pack-main">
               <span class="pack-eyebrow">증명사진 완성 팩</span>
               <b class="pack-h">사진관 안 가고 증명사진 완성하기</b>
               <p class="pack-lead">얼굴은 그대로, 배경·의상만 단정하게</p>
               <ul class="pack-list">
                  <li>배경을 흰색으로 바꿔요</li>
                  <li>옷은 셔츠·정장 상의·원래 옷 중에서 골라요</li>
                  <li>밝기·피부톤만 가볍게 정리해요</li>
                  <li>규격별 파일과 인쇄용 배치 파일로 드려요</li>
               </ul>
               <p class="pack-keep">얼굴 모양과 헤어스타일은 바꾸지 않아요.</p>
            </div>
            <div class="pack-buy">
               <span class="pack-price"><small>취업·이력서·시험 접수용 (여권·신분증용 제외)</small><b>4,900원</b></span>
               <button type="button" class="pack-go">완성 팩 보기</button>
            </div>
         </div>
         <button type="button" class="pack-x" aria-label="닫기">×</button>`;
      box.querySelector(".pack-x").addEventListener("click", () => box.remove());
      box.querySelector(".pack-go").addEventListener("click", () => {
         SlimIO.event("pack-offer-click", props());
         dialog().showModal();
      });
      return box;
   }

   let dlg = null;
   function dialog() {
      if (dlg) return dlg;
      dlg = document.createElement("dialog");
      dlg.className = "pack-dlg";
      dlg.id = "packdlg";
      dlg.setAttribute("aria-labelledby", "packdlg-h");
      // 12/30 (owner: '필요한 이미지는 뮤즈한테 받아서 사용해', HANDOFF 2-124): the picture on top shows what the pack holds
      // (single sizes + a print sheet, AI sample by Muse) instead of the model photo, which said nothing about the files.
      // 12/30 copy (owner: '3번 신청 창 문구도 고쳐줘', HANDOFF 2-123 ③): it opened on '아직 준비 중이에요' alone, without the
      // price or what you get, and said nothing about how it'd work. Now: product + price first, what changes and what
      // doesn't, that signing up costs nothing, and that how/when/refunds come in the launch notice (none of that is decided
      // yet, so no promise of a time or a method here). No launch discount: the price is the owner's call.
      dlg.innerHTML = `
         <figure class="pack-pic">
            <img src="/img/pack/sora-pack-contents.webp?v=1230" width="840" height="405" alt="완성 팩 예시: 규격별 증명사진 파일 3장과 여러 장을 한 장에 배치한 인쇄용 파일" decoding="async" />
            <span class="pack-tag pack-sizes">규격별 파일</span>
            <span class="pack-tag pack-sheet">인쇄용 배치 파일</span>
            <figcaption class="pack-ai">AI 샘플 이미지</figcaption>
         </figure>
         <form id="packform">
            <span class="pack-eyebrow">출시 준비 중</span>
            <h3 id="packdlg-h">증명사진 완성 팩 <b>4,900원</b></h3>
            <ul class="pack-list">
               <li>배경은 흰색, 옷은 셔츠·정장 상의·원래 옷 중에서 골라요</li>
               <li>얼굴 모양과 헤어스타일은 그대로예요</li>
            </ul>
            <p class="pack-how">아직 준비 중이라 지금은 알림 신청만 받아요(무료). 출시되면 가장 먼저 알려드리고,
               받는 방법·완성까지 걸리는 시간·환불 기준도 그 안내에 함께 적어 드릴게요.</p>
            <fieldset>
               <legend>어디에 쓰실 건가요?</legend>
               ${USES.map(([v, l, n], i) => `<label><input type="radio" name="use" value="${v}"${i ? "" : " required"} /> <span>${l}${n ? `<small>${n}</small>` : ""}</span></label>`).join("")}
            </fieldset>
            <label class="pack-mail"><span>이메일 <small>(선택)</small></span>
               <input type="email" name="email" autocomplete="email" maxlength="254" placeholder="name@example.com" />
            </label>
            <p class="pack-note">이메일은 출시 안내 한 번에만 써요. 안내를 보내면 바로, 늦어도 받은 날부터 6개월 안에 지워요.
               <a href="/ko/privacy.html#waitlist" target="_blank" rel="noopener">개인정보 처리방침</a></p>
            <input type="text" name="website" class="pack-hp" tabindex="-1" autocomplete="off" aria-hidden="true" />
            <p class="pack-msg" role="status" hidden></p>
            <div class="pack-btns">
               <button type="submit" class="pack-go">알림 신청</button>
               <button type="button" class="pack-close">닫기</button>
            </div>
         </form>`;
      document.body.appendChild(dlg);
      let counted = false;
      const form = dlg.querySelector("form"), msg = dlg.querySelector(".pack-msg"), send = form.querySelector('button[type="submit"]');
      dlg.querySelector(".pack-close").addEventListener("click", () => dlg.close());
      dlg.addEventListener("click", (e) => { if (e.target === dlg) dlg.close(); });   // a tap outside the box
      form.addEventListener("submit", async (e) => {
         e.preventDefault();
         const use = (form.querySelector('input[name="use"]:checked') || {}).value || "";
         const email = form.email.value.trim();
         send.disabled = true;
         let mail = "no";   // one pack-waitlist per visitor; a retry after a failed save sends no second event
         if (email) {
            mail = await fetch(API_BASE + "/api/waitlist", {
               method: "POST", headers: { "Content-Type": "application/json" },
               body: JSON.stringify({ email, use, preset: preset(), website: form.website.value }),
            }).then((r) => (r.ok ? "yes" : "failed"), () => "failed");
         }
         if (!counted) { counted = true; SlimIO.event("pack-waitlist", props({ use, email: mail })); }
         msg.hidden = false;
         if (mail === "failed") {
            msg.textContent = "이메일을 저장하지 못했어요. 신청은 기록됐어요. 잠시 뒤 다시 해 주세요.";
            send.disabled = false;
            return;
         }
         msg.textContent = mail === "yes" ? "신청됐어요. 출시되면 이 이메일로 한 번 알려드릴게요." : "신청됐어요. 고마워요!";
         form.querySelectorAll("fieldset, .pack-mail, .pack-note").forEach((el) => (el.hidden = true));
         send.hidden = true;
      });
      return dlg;
   }

   // pack-offer-view counts a card someone saw: half of it on screen once (no IntersectionObserver: on insert)
   function seen(box) {
      const send = () => SlimIO.event("pack-offer-view", props());
      if (typeof IntersectionObserver !== "function") return send();
      const io = new IntersectionObserver((es) => {
         if (es.some((e) => e.isIntersecting)) { io.disconnect(); send(); }
      }, { threshold: 0.5 });
      io.observe(box);
   }

   function show() {
      if (shownHere || shownBefore()) return;
      const result = document.getElementById("result");
      if (!result || typeof HTMLDialogElement !== "function") return;   // a browser without <dialog> doesn't get the offer
      if (!result.querySelector("a[download]") || result.offsetParent === null) return;   // no finished photo on screen yet
      shownHere = true;
      try { sessionStorage.setItem(KEY, "shown"); } catch (e) {}
      const box = card();
      result.after(box);   // right under the result box and its download button, outside it (the box dims while it remakes)
      seen(box);
   }

   // when the first finished photo (its download button) appears. compress-image.js fills #list, then shows #result.
   const list = document.getElementById("list");
   if (list) new MutationObserver(() => { if (!shownHere) show(); }).observe(list, { childList: true });
})();
