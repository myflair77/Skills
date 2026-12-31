// 온나라 접수대기함 현재 목록 조회 (읽기 전용)
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

export async function fetchQueue({ taskSpaceId = 0 } = {}) {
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
    if (!onnaraTab) {
      throw new Error("온나라 문서 탭을 찾지 못했습니다.");
    }
    const page = onnaraTab.label ? task.page(onnaraTab.label) : task.userPage();

    // 접수대기함 클릭해 최신 목록 로드
    await page.click('role:link[name="접수대기함 :"]');
    await sleep(1800);

    const data = await page.evaluate(() => {
      const iframe = Array.from(document.querySelectorAll("iframe")).find(
        (f) => f.title === "업무영역" || (f.src || "").includes("act_wil")
      );
      if (!iframe || !iframe.contentDocument) {
        return { error: "접수대기함 업무영역 iframe을 찾지 못했습니다." };
      }
      const doc = iframe.contentDocument;
      const heading = doc.querySelector("h3")?.textContent?.trim() || "";
      const rows = Array.from(doc.querySelectorAll("table tr"))
        .filter((tr) => tr.querySelector('input[type="checkbox"]') && tr.querySelectorAll("td").length >= 6)
        .map((tr) => {
          const tds = Array.from(tr.querySelectorAll("td")).map((td) =>
            td.textContent.replace(/\s+/g, " ").trim()
          );
          return {
            date: tds[1],
            docno: tds[2],
            title: tds[3],
            sender: tds[4],
            type: tds[5],
          };
        });
      return { url: iframe.contentWindow.location.href, heading, count: rows.length, rows };
    });

    return data;
  } finally {
    await task.finish({ keep: [] });
  }
}

// 직접 실행 시 JSON 출력
const isMain = import.meta.url === `file:///${process.argv[1]?.replace(/\\/g, "/")}` ||
  (globalThis.egoMain !== false && !globalThis.__ONNARA_IMPORT_ONLY__);

if (isMain) {
  const result = await fetchQueue();
  console.log(JSON.stringify(result, null, 2));
}
