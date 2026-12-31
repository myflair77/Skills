// [확인필요] 문서의 본문 요지만 읽기 전용으로 확인 (접수/이송 버튼 클릭 금지)
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

export async function peekDocumentBody(docno, { taskSpaceId = 0, maxChars = 1200 } = {}) {
  if (!docno) {
    throw new Error("확인할 문서번호(docno)가 필요합니다.");
  }

  const spaces = await listTaskSpaces();
  const target = spaces.find((s) => s.id === taskSpaceId) || spaces.find((s) =>
    (s.recentTabTitles || []).some((t) => t.includes("온나라"))
  );
  if (!target) {
    throw new Error("열려 있는 온나라 브라우저 창(TaskSpace)을 찾지 못했습니다.");
  }

  const task = target.ownership === "user"
    ? await claimTaskSpace(target.id)
    : target.ownership === "agentDelegatedToUser"
      ? await takeOverTaskSpace(target.id)
      : await useTaskSpace(target.id);

  let previewPage = null;

  try {
    const tabs = await task.tabs();
    const onnaraTab = tabs.find((t) => (t.title || "").includes("온나라"));
    if (!onnaraTab) throw new Error("온나라 문서 탭을 찾지 못했습니다.");
    const page = onnaraTab.label ? task.page(onnaraTab.label) : task.userPage();

    // 접수대기함에 있는지 확인 후, 지정된 문서번호 행 찾기
    const rowInfo = await page.evaluate((targetDocno) => {
      const iframe = Array.from(document.querySelectorAll("iframe")).find(
        (f) => f.title === "업무영역" || (f.src || "").includes("act_wil")
      );
      if (!iframe || !iframe.contentDocument) return { error: "no act_wil iframe" };
      const doc = iframe.contentDocument;
      const rows = Array.from(doc.querySelectorAll("table tr")).filter(
        (tr) => tr.querySelector('input[type="checkbox"]') && tr.querySelectorAll("td").length >= 6
      );
      for (const tr of rows) {
        const tds = tr.querySelectorAll("td");
        const dno = tds[2].textContent.replace(/\s+/g, " ").trim();
        if (dno === targetDocno) {
          return {
            found: true,
            docno: dno,
            title: tds[3].textContent.replace(/\s+/g, " ").trim(),
            sender: tds[4].textContent.replace(/\s+/g, " ").trim(),
          };
        }
      }
      return { found: false };
    }, docno);

    if (rowInfo.error || !rowInfo.found) {
      return { docno, error: rowInfo.error || "접수대기함에서 해당 문서번호를 찾지 못했습니다." };
    }

    // 신뢰 클릭으로 제목 셀 열어 미리보기 팝업 확인
    const beforeLabels = new Set((await task.tabs()).map((t) => t.label));
    const snap = await page.snapshot({ scope: "full_page" });
    const rowChunk = snap.split(/(?=\n\s*row\b)/).find((ch) => ch.includes(`"${docno}"`));
    const clickableMatch = rowChunk?.match(/clickable\s+"[^"]*"\s+@(\d+)/);
    if (!clickableMatch) {
      return { docno, error: "제목 클릭 요소(@ref)를 찾지 못했습니다." };
    }
    const titleRef = `@${clickableMatch[1]}`;
    const receipt = await page.click(titleRef);

    let pLabel = receipt?.popups?.[0]?.label;
    if (!pLabel) {
      const start = Date.now();
      while (Date.now() - start < 8000) {
        const cur = await task.tabs();
        const foundTab = cur.find((t) => !beforeLabels.has(t.label));
        if (foundTab) {
          pLabel = foundTab.label;
          break;
        }
        await sleep(300);
      }
    }

    if (!pLabel) {
      return { docno, title: rowInfo.title, sender: rowInfo.sender, error: "미리보기 팝업이 열리지 않았습니다." };
    }

    previewPage = task.page(pLabel);
    await previewPage.waitForLoadState().catch(() => {});
    await sleep(1200);

    // 본문 텍스트(내부 iframe 포함) 읽기 전용 추출
    const extracted = await previewPage.evaluate((limit) => {
      const readDocText = (d) => {
        if (!d) return "";
        try {
          const clone = d.body?.cloneNode(true);
          if (!clone) return "";
          clone.querySelectorAll("script, style, nav").forEach((el) => el.remove());
          return (clone.innerText || clone.textContent || "").replace(/\s+/g, " ").trim();
        } catch {
          return "";
        }
      };
      const parts = [readDocText(document)];
      document.querySelectorAll("iframe").forEach((f) => {
        try {
          const txt = readDocText(f.contentDocument);
          if (txt && txt.length > 20) parts.push(txt);
        } catch {
          // cross-origin iframe ignore
        }
      });
      const combined = parts.filter(Boolean).join("\n---\n");
      return {
        popupTitle: document.title,
        excerpt: combined.slice(0, limit),
        truncated: combined.length > limit,
      };
    }, maxChars);

    return {
      docno: rowInfo.docno,
      title: rowInfo.title,
      sender: rowInfo.sender,
      ...extracted,
    };
  } finally {
    if (previewPage) {
      await previewPage.acceptDialog().catch(() => {});
      await previewPage.close().catch(() => {});
    }
    await task.finish({ keep: [] });
  }
}
