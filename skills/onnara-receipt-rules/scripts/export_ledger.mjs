// 온나라 문서등록대장(구분=접수) 지정 기간 CSV 엑셀 다운로드
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

export async function exportLedgerCsv({
  startDate, // 예: "2026.07.01"
  endDate,   // 예: "2026.12.31"
  saveDir,   // 절대 경로 (슬래시 권장)
  taskSpaceId = 0,
} = {}) {
  if (!startDate || !endDate || !saveDir) {
    throw new Error("startDate, endDate, saveDir가 모두 필요합니다.");
  }
  const compact = (d) => d.replace(/[^0-9]/g, "");
  const sComp = compact(startDate);
  const eComp = compact(endDate);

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

  try {
    const tabs = await task.tabs();
    const onnaraTab = tabs.find((t) => (t.title || "").includes("온나라"));
    if (!onnaraTab) throw new Error("온나라 문서 탭을 찾지 못했습니다.");
    const page = onnaraTab.label ? task.page(onnaraTab.label) : task.userPage();

    // 문서대장 열기
    await page.click('role:link[name="문서대장"]');
    await sleep(1500);

    // 구분=접수 및 모든 날짜(표시+hidden) 입력 후 searchList() 실행
    await page.evaluate(({ startDate, endDate, sComp, eComp }) => {
      const iframe = Array.from(document.querySelectorAll("iframe")).find(
        (f) => f.title === "업무영역" || (f.src || "").includes("ctrldeptviewsource")
      );
      if (!iframe || !iframe.contentDocument) throw new Error("문서등록대장 iframe을 찾지 못했습니다.");
      const doc = iframe.contentDocument;
      const setVal = (sel, val) => {
        const el = doc.querySelector(sel);
        if (el) el.value = val;
      };
      setVal('select[name="rcvflagfilter"]', "R");
      setVal('input[name="reportsday"]', sComp);
      setVal('input[name="reporteday"]', eComp);
      setVal('input[name="searchsday_value"]', sComp);
      setVal('input[name="searcheday_value"]', eComp);
      setVal('input[name="searchsday_disp"]', startDate);
      setVal('input[name="searcheday_disp"]', endDate);
      const searchBtn = doc.querySelector('a[onclick*="searchList"]');
      if (!searchBtn) throw new Error("searchList 버튼을 찾지 못했습니다.");
      searchBtn.click();
    }, { startDate, endDate, sComp, eComp });

    await sleep(4000);

    const verified = await page.evaluate(() => {
      const iframe = Array.from(document.querySelectorAll("iframe")).find(
        (f) => f.title === "업무영역" || (f.src || "").includes("ctrldeptviewsource")
      );
      const doc = iframe.contentDocument;
      const rcv = doc.querySelector('select[name="rcvflagfilter"]');
      return {
        rcvText: rcv?.options[rcv.selectedIndex]?.text,
        sday: doc.querySelector('input[name="searchsday_disp"]')?.value,
        eday: doc.querySelector('input[name="searcheday_disp"]')?.value,
      };
    });

    // 엑셀다운로드 메뉴 열고 다운로드 대기
    await page.evaluate(() => {
      const iframe = Array.from(document.querySelectorAll("iframe")).find(
        (f) => f.title === "업무영역" || (f.src || "").includes("ctrldeptviewsource")
      );
      iframe.contentDocument.querySelector('button[title="엑셀다운로드"]').click();
    });
    await sleep(400);

    const downloadPromise = page.waitForEvent("download", { timeout: 90_000 });
    await page.evaluate(() => {
      const iframe = Array.from(document.querySelectorAll("iframe")).find(
        (f) => f.title === "업무영역" || (f.src || "").includes("ctrldeptviewsource")
      );
      const tr0 = iframe.contentDocument.querySelector("#tr_0");
      if (!tr0) throw new Error("엑셀다운로드 메뉴 항목(#tr_0)을 찾지 못했습니다.");
      tr0.click();
    });

    const dl = await downloadPromise;
    const filename = dl.suggestedFilename() || `문서등록대장_${sComp}_${eComp}.csv`;
    const cleanDir = saveDir.replace(/\\/g, "/").replace(/\/+$/, "");
    const savePath = `${cleanDir}/${filename}`;
    await dl.saveAs(savePath);
    const fs = await import("node:fs/promises");
    const st = await fs.stat(savePath);

    return { verified, filename, savePath, bytes: st.size };
  } finally {
    await task.finish({ keep: [] });
  }
}
