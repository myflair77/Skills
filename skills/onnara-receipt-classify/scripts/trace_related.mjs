// 관련 문서번호(예: OO시 OO과-12345)를 온나라 문서등록대장에서 역추적해 원 발송자(보고자) 조회
// 읽기 전용, 완료 후 접수대기함으로 반드시 복귀
import { extractBodyFromCurrentPage, resolveMyDept } from "./peek_doc.mjs";

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

function formatDot(d) {
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  return `${y}.${m}.${day}`;
}

function parseDotDate(str) {
  if (!str) return null;
  const m = String(str).match(/(\d{4})[.\-/](\d{1,2})[.\-/](\d{1,2})/);
  if (!m) return null;
  return new Date(Number(m[1]), Number(m[2]) - 1, Number(m[3]));
}

async function openLedgerView(page) {
  await page.click('role:link[name="문서대장"]');
  await sleep(1600);
}

async function returnToQueueView(page) {
  await page.click('role:link[name="접수대기함 :"]').catch(() => {});
  await sleep(1000);
}

async function runSingleLedgerSearch(page, docNumber, { rcvFlag = "P", startDate = null, endDate = null } = {}) {
  await page.evaluate(
    ({ docNumber, rcvFlag, startDate, endDate }) => {
      const f = Array.from(document.querySelectorAll("iframe")).find(
        (x) => x.title === "업무영역" || (x.src || "").includes("ctrldeptviewsource")
      );
      if (!f || !f.contentDocument) throw new Error("문서등록대장 iframe을 찾지 못했습니다.");
      const d = f.contentDocument;

      const rcvSel = d.querySelector('select[name="rcvflagfilter"]');
      if (rcvSel) rcvSel.value = rcvFlag;

      const keySel = d.querySelector('select[name="sSearchkey"]');
      if (keySel) keySel.value = "descdocno";

      const txtIn = d.querySelector('input[name="searchtext_disp"]');
      if (txtIn) txtIn.value = String(docNumber);

      if (startDate && endDate) {
        const sComp = startDate.replace(/[^0-9]/g, "");
        const eComp = endDate.replace(/[^0-9]/g, "");
        const setVal = (sel, val) => {
          const el = d.querySelector(sel);
          if (el) el.value = val;
        };
        setVal('input[name="reportsday"]', sComp);
        setVal('input[name="reporteday"]', eComp);
        setVal('input[name="searchsday_value"]', sComp);
        setVal('input[name="searcheday_value"]', eComp);
        setVal('input[name="searchsday_disp"]', startDate);
        setVal('input[name="searcheday_disp"]', endDate);
      }

      const btn = d.querySelector('a[onclick*="searchList"]');
      if (!btn) throw new Error("문서등록대장 searchList 버튼을 찾지 못했습니다.");
      btn.click();
    },
    { docNumber, rcvFlag, startDate, endDate }
  );

  await sleep(2200);

  return await page.evaluate((targetNum) => {
    const f = Array.from(document.querySelectorAll("iframe")).find(
      (x) => x.title === "업무영역" || (x.src || "").includes("ctrldeptviewsource")
    );
    if (!f || !f.contentDocument) return [];
    const d = f.contentDocument;
    const rows = Array.from(d.querySelectorAll("table tr"))
      .filter((tr) => tr.querySelector('input[name="chkDocId"]'))
      .map((tr) =>
        Array.from(tr.querySelectorAll("td")).map((td) =>
          td.textContent.replace(/\s+/g, " ").trim()
        )
      )
      .filter((tds) => tds.length >= 9)
      .map((tds) => ({
        docNumber: tds[1],
        reportDate: tds[2],
        title: tds[3],
        recipient: tds[4],
        author: tds[5],
        reviewer: tds[6],
        reviewerTitle: tds[7],
        status: tds[8],
      }));

    const exact = rows.filter((r) => r.docNumber === String(targetNum));
    return exact.length > 0 ? exact : rows;
  }, docNumber);
}

async function queryLedgerWithFallback(page, docNumber, { refDate = null, rcvFlag = "P" } = {}) {
  const now = new Date();
  const parsedRef = parseDotDate(refDate);

  let initStart = null;
  let initEnd = null;
  if (parsedRef) {
    const s = new Date(parsedRef);
    s.setDate(s.getDate() - 30);
    const e = new Date(parsedRef);
    e.setDate(e.getDate() + 7);
    if (e > now) e.setTime(now.getTime());
    initStart = formatDot(s);
    initEnd = formatDot(e);
  }

  // 1차: 구분=생산(P) (refDate가 있으면 +-여유 범위)
  let matches = await runSingleLedgerSearch(page, docNumber, {
    rcvFlag,
    startDate: initStart,
    endDate: initEnd,
  });
  if (matches.length > 0) return matches;

  // 2차: 최근 1년으로 확장
  const yearAgo = new Date(now);
  yearAgo.setFullYear(yearAgo.getFullYear() - 1);
  matches = await runSingleLedgerSearch(page, docNumber, {
    rcvFlag,
    startDate: formatDot(yearAgo),
    endDate: formatDot(now),
  });
  if (matches.length > 0) return matches;

  // 3차: 구분=전체(A) 최근 1년
  if (rcvFlag !== "A") {
    matches = await runSingleLedgerSearch(page, docNumber, {
      rcvFlag: "A",
      startDate: formatDot(yearAgo),
      endDate: formatDot(now),
    });
  }
  return matches;
}

async function connectOnnaraTask(taskSpaceId = 0) {
  const spaces = await listTaskSpaces();
  const target =
    spaces.find((s) => s.id === taskSpaceId) ||
    spaces.find((s) => (s.recentTabTitles || []).some((t) => t.includes("온나라")));
  if (!target) {
    throw new Error("열려 있는 온나라 브라우저 창(TaskSpace)을 찾지 못했습니다.");
  }

  const task =
    target.ownership === "user"
      ? await claimTaskSpace(target.id)
      : target.ownership === "agentDelegatedToUser"
        ? await takeOverTaskSpace(target.id)
        : await useTaskSpace(target.id);

  const tabs = await task.tabs();
  const onnaraTab = tabs.find((t) => (t.title || "").includes("온나라"));
  if (!onnaraTab) {
    await task.finish({ keep: [] });
    throw new Error("온나라 문서 탭을 찾지 못했습니다.");
  }
  const page = onnaraTab.label ? task.page(onnaraTab.label) : task.userPage();
  return { task, page, tabTitle: onnaraTab.title || "" };
}

export async function lookupLedgerByDocNo(
  docNumber,
  { refDate = null, rcvFlag = "P", taskSpaceId = 0 } = {}
) {
  if (!docNumber) throw new Error("조회할 문서번호(docNumber)가 필요합니다.");
  const { task, page } = await connectOnnaraTask(taskSpaceId);
  try {
    await openLedgerView(page);
    return await queryLedgerWithFallback(page, String(docNumber), { refDate, rcvFlag });
  } finally {
    await returnToQueueView(page);
    await task.finish({ keep: [] });
  }
}

export async function traceRelatedAuthors(
  docnos,
  { myDept = null, maxChars = 1500, taskSpaceId = 0 } = {}
) {
  const list = Array.isArray(docnos) ? docnos.filter(Boolean) : [docnos].filter(Boolean);
  if (list.length === 0) return [];

  const { task, page, tabTitle } = await connectOnnaraTask(taskSpaceId);
  const resolvedDept = await resolveMyDept(tabTitle, myDept);
  let movedToLedger = false;

  try {
    // 1. 접수대기함에서 각 문서의 본문/관련문서번호 추출 (팝업 미오픈)
    const bodyResults = [];
    for (const dno of list) {
      const info = await extractBodyFromCurrentPage(page, dno, {
        maxChars,
        myDept: resolvedDept,
      });
      bodyResults.push(info);
    }

    // 2. 조회할 고유 관련문서번호 수집
    const refMap = new Map();
    for (const item of bodyResults) {
      for (const ref of item.relatedRefs || []) {
        if (!refMap.has(ref.number)) {
          refMap.set(ref.number, ref.date || null);
        }
      }
    }

    // 3. 문서등록대장 이동 후 일괄 조회
    const ledgerCache = new Map();
    if (refMap.size > 0) {
      await openLedgerView(page);
      movedToLedger = true;
      for (const [num, refDate] of refMap.entries()) {
        const matches = await queryLedgerWithFallback(page, num, { refDate, rcvFlag: "P" });
        ledgerCache.set(num, matches);
      }
    }

    // 4. 결과 조합
    return bodyResults.map((item) => {
      const ledgerMatches = [];
      for (const ref of item.relatedRefs || []) {
        const found = ledgerCache.get(ref.number) || [];
        for (const m of found) {
          ledgerMatches.push({ ref: ref.raw, ...m });
        }
      }
      const primary = ledgerMatches.find((m) => m.author) || null;
      const recommendedAuthor = primary ? primary.author : null;
      const deptLabel = resolvedDept || "우리 부서";
      const reason = primary
        ? `관련문서(${deptLabel}-${primary.docNumber}) 발송자 ${primary.author} 회신`
        : item.relatedRefs?.length
          ? `관련문서(${item.relatedRefs.map((r) => r.number).join(",")}) 발견했으나 문서등록대장 일치 건 없음`
          : item.hasPdf && item.source === "DFT50:pdf_only"
            ? "본문 XML(DFT14) 없음 — PDF 확인 필요"
            : "본문 내 우리 부서 관련 문서번호 없음";

      return {
        docno: item.docno,
        title: item.title,
        sender: item.sender,
        source: item.source,
        myDept: resolvedDept,
        error: item.error || null,
        relatedRefs: item.relatedRefs || [],
        ledgerMatches,
        recommendedAuthor,
        reason,
        excerpt: item.excerpt || "",
      };
    });
  } finally {
    if (movedToLedger) {
      await returnToQueueView(page);
    }
    await task.finish({ keep: [] });
  }
}

export async function traceRelatedAuthor(docno, opts = {}) {
  const results = await traceRelatedAuthors([docno], opts);
  return results[0];
}
