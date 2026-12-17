// 증명사진 '완성 팩' 수요 테스트 (HANDOFF 2-118; 사장님 2026-12-17 승인, 4,900원·파일만).
// 결제는 없고 관심만 잰다. /ko/compress-id-photo.html에서만, 결과를 처음 내려받은 뒤 결과 바로 아래에
// 카드 한 장을 세션당 한 번 보여 준다. 다운로드는 막지도 늦추지도 않는다.
// 카드의 [완성 팩 보기] → 사전신청 창: '아직 준비 중' 안내, 용도 1문항, 이메일(선택). 가짜 결제 화면 없음.
// 여권·신분증용은 카드 문구에서 뺐고(반려 우려), 접수 보장 문구는 쓰지 않는다.
// Umami: pack-offer-view(노출 = 분모) · pack-offer-click · pack-waitlist. 모두 price·preset(도구에서 고른 규격),
// pack-waitlist엔 use(용도)와 email(yes/no/failed). 이메일 주소는 Umami로 보내지 않고 /api/waitlist(server.cjs)에만.
(() => {
   // SlimIO (lib.js) is a top-level const: shared between scripts, but not a property of window
   if (typeof SlimIO === "undefined" || SlimIO.lang !== "ko" || !/\/ko\/compress-id-photo(\.html)?$/.test(location.pathname)) return;
   const PRICE = 4900, KEY = "slimio.idpack";
   const USES = [["job", "취업·이력서"], ["exam", "시험 접수"], ["id", "여권·신분증"], ["etc", "기타"]];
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
      // 소라(AI 광고 모델) 사진, Muse 전달 2026-12-17: 넓은 화면은 4:3, 휴대폰은 4:5. 실제 고객 사진이 아니라서
      // 'AI 샘플 이미지'를 작게 표시한다(손에 든 증명사진은 실루엣). 카드가 뜰 때만 불러온다.
      box.innerHTML = `
         <figure class="pack-pic">
            <picture>
               <source media="(max-width: 560px)" srcset="/img/pack/sora-mobile-4x5.jpg" width="600" height="750" />
               <img src="/img/pack/sora-card-4x3.jpg" width="640" height="480" alt="증명사진 카드를 들고 있는 AI 모델" decoding="async" />
            </picture>
            <figcaption class="pack-ai">AI 샘플 이미지</figcaption>
         </figure>
         <div class="pack-tx">
            <span class="pack-eyebrow">증명사진 완성 팩</span>
            <b class="pack-h">사진관 안 가고 증명사진 완성하기</b>
            <p class="pack-p">셀카 배경을 흰색으로 바꾸고 밝기·피부톤만 가볍게 정리해 규격별 파일과 인쇄용 배치 파일로 드려요. 얼굴 모양은 바꾸지 않아요.</p>
            <div class="pack-buy">
               <span class="pack-price"><small>취업·이력서·시험 접수용</small><b>4,900원</b></span>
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
      dlg.innerHTML = `
         <figure class="pack-pic">
            <img src="/img/pack/sora-card-4x3.jpg" width="640" height="480" alt="" decoding="async" />
            <figcaption class="pack-ai">AI 샘플 이미지</figcaption>
         </figure>
         <form id="packform">
            <h3 id="packdlg-h">아직 준비 중이에요</h3>
            <p>출시되면 가장 먼저 알려드릴게요.</p>
            <fieldset>
               <legend>어디에 쓰실 건가요?</legend>
               ${USES.map(([v, l], i) => `<label><input type="radio" name="use" value="${v}"${i ? "" : " required"} /> ${l}</label>`).join("")}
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

   function show() {
      if (shownHere || shownBefore()) return;
      const result = document.getElementById("result");
      if (!result || typeof HTMLDialogElement !== "function") return;   // a browser without <dialog> doesn't get the offer
      shownHere = true;
      try { sessionStorage.setItem(KEY, "shown"); } catch (e) {}
      result.after(card());
      SlimIO.event("pack-offer-view", props());
   }

   // after a real download: a result's own link or the ZIP button. setTimeout lets the download start first.
   document.addEventListener("click", (e) => {
      const a = e.target.closest && e.target.closest("#result a[download], #dlzip");
      if (a) setTimeout(show, 600);
   }, true);
})();
