// 승인된 문서번호 묶음의 담당자별 일괄접수 실행 + 실행 이력 로그(receipt_log.csv) 자동 누적
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

const csvEscape = (v) => {
  const s = String(v ?? "");
  return /[",\r\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
};

export async function appendReceiptLog(entries, logPath) {
  if (!Array.isArray(entries) || entries.length === 0) return { logged: 0, logPath };
  const fs = await import("node:fs/promises");
  const path = await import("node:path");
  const os = await import("node:os");
  const targetPath = logPath || path.join(os.homedir(), ".config", "onnara-receipt", "receipt_log.csv");
  await fs.mkdir(path.dirname(targetPath), { recursive: true });

  let exists = false;
  try {
    await fs.access(targetPath);
    exists = true;
  } catch {
    exists = false;
  }

  const lines = [];
  if (!exists) {
    lines.push("\uFEFF일시,문서번호,제목,발신부서,원래담당자,실제접수자,대직여부,비고");
  }
  const now = new Date();
  const stamp = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}-${String(now.getDate()).padStart(2, "0")} ${String(now.getHours()).padStart(2, "0")}:${String(now.getMinutes()).padStart(2, "0")}:${String(now.getSeconds()).padStart(2, "0")}`;
  for (const e of entries) {
    lines.push([
      stamp,
      e.docno,
      e.title,
      e.sender,
      e.originalAssignee || e.assignee,
      e.assignee,
      e.substitute ? "Y" : "N",
      e.note || "",
    ].map(csvEscape).join(","));
  }
  await fs.appendFile(targetPath, lines.join("\r\n") + "\r\n", "utf8");
  return { logged: entries.length, logPath: targetPath };
}

export async function runBatchReceive(batches, { taskSpaceId = 0, logPath } = {}) {
  if (!Array.isArray(batches) || batches.length === 0) {
    throw new Error("실행할 batches 배열이 비어 있습니다.");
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

  let keepOnError = false;
  const results = [];

  try {
    const tabs = await task.tabs();
    const onnaraTab = tabs.find((t) => (t.title || "").includes("온나라"));
    if (!onnaraTab) {
      throw new Error("온나라 문서 탭을 찾지 못했습니다.");
    }
    const p2 = onnaraTab.label ? task.page(onnaraTab.label) : task.userPage();

    const waitForTab = async (titlePart, existingLabels, timeoutMs = 10000) => {
      const start = Date.now();
      while (Date.now() - start < timeoutMs) {
        const cur = await task.tabs();
        const found = cur.find((t) => !existingLabels.has(t.label) && (t.title || "").includes(titlePart));
        if (found) return found;
        await sleep(300);
      }
      return null;
    };

    // 시작 시 접수대기함 최신화
    await p2.click('role:link[name="접수대기함 :"]');
    await sleep(1500);

    for (const batch of batches) {
      const { assignee, docnos } = batch;
      if (!assignee || !Array.isArray(docnos) || docnos.length === 0) continue;

      // 1. 지정된 문서번호만 정확히 체크 (신규 유입 문서·제외 건 보호)
      const checkRes = await p2.evaluate((targetDocnos) => {
        const iframe = Array.from(document.querySelectorAll("iframe")).find(
          (f) => f.title === "업무영역" || (f.src || "").includes("act_wil")
        );
        if (!iframe || !iframe.contentDocument) return { error: "no act_wil iframe" };
        const doc = iframe.contentDocument;
        doc.querySelectorAll('input[type="checkbox"]').forEach((cb) => {
          if (cb.checked) cb.click();
        });
        const matched = [];
        const rows = Array.from(doc.querySelectorAll("table tr")).filter(
          (tr) => tr.querySelector('input[type="checkbox"]') && tr.querySelectorAll("td").length >= 6
        );
        for (const tr of rows) {
          const tds = tr.querySelectorAll("td");
          const dno = tds[2].textContent.replace(/\s+/g, " ").trim();
          if (targetDocnos.includes(dno)) {
            const cb = tr.querySelector('input[type="checkbox"]');
            if (!cb.checked) cb.click();
            matched.push({
              docno: dno,
              checked: cb.checked,
              title: tds[3].textContent.replace(/\s+/g, " ").trim(),
              sender: tds[4].textContent.replace(/\s+/g, " ").trim(),
            });
          }
        }
        return { totalRows: rows.length, matched };
      }, docnos);

      if (checkRes.error || !checkRes.matched || checkRes.matched.length === 0) {
        results.push({ assignee, ok: false, reason: "no matching rows", checkRes });
        continue;
      }

      // 2. 신뢰 클릭으로 일괄접수 팝업 열기
      const beforeTabs1 = new Set((await task.tabs()).map((t) => t.label));
      const clickReceipt = await p2.click('role:link[name="일괄접수"]');
      let batchLabel = clickReceipt?.popups?.[0]?.label;
      let batchPage = batchLabel ? task.page(batchLabel) : null;
      if (!batchPage) {
        const tab = await waitForTab("문서관리카드 일괄접수", beforeTabs1, 8000);
        if (tab) {
          batchLabel = tab.label;
          batchPage = task.page(tab.label);
        }
      }
      if (!batchPage) {
        keepOnError = true;
        results.push({ assignee, ok: false, reason: "batch popup did not open", clickReceipt });
        break;
      }
      await batchPage.waitForLoadState().catch(() => {});
      await sleep(600);

      // 3. 신뢰 클릭으로 담당지정 팝업 열기
      const beforeTabs2 = new Set((await task.tabs()).map((t) => t.label));
      const dReceipt = await batchPage.click('role:link[name="담당지정"]');
      let assigneeLabel = dReceipt?.popups?.[0]?.label;
      let assigneePage = assigneeLabel ? task.page(assigneeLabel) : null;
      if (!assigneePage) {
        const assigneeTab = await waitForTab("담당지정", beforeTabs2, 10000);
        if (assigneeTab) {
          assigneeLabel = assigneeTab.label;
          assigneePage = task.page(assigneeTab.label);
        }
      }
      if (!assigneePage) {
        keepOnError = true;
        results.push({ assignee, ok: false, reason: "assignee popup did not open" });
        break;
      }
      await assigneePage.waitForLoadState().catch(() => {});
      await sleep(1000);

      // 4. 단일 행 경계 안에서 담당자 정확 매칭 (다른 행 오매칭 방지)
      const snap = await assigneePage.snapshot({ scope: "full_page" });
      const rowChunks = snap.split(/(?=\n\s*row @\d+)/);
      const matchingChunk = rowChunks.find(
        (ch) => ch.trimStart().startsWith("row @") && ch.includes(`"${assignee}"`)
      );
      if (!matchingChunk) {
        keepOnError = true;
        results.push({ assignee, ok: false, reason: `exact row not found for ${assignee}` });
        break;
      }
      const rowRef = `@${matchingChunk.match(/row @(\d+)/)[1]}`;
      await assigneePage.click(rowRef);
      await assigneePage.click('role:button[name="아래로이동"]');
      await sleep(500);

      // 5. 하단 처리경로 목록에 정확한 담당자 추가 여부 검증
      const verifyAdded = await assigneePage.evaluate((targetName) => {
        const bottomText = Array.from(document.querySelectorAll("table"))
          .map((t) => t.textContent)
          .join(" ");
        return {
          emptyMsg: bottomText.includes("지정된 처리경로 정보가 없습니다"),
          hasName: bottomText.includes(targetName),
        };
      }, assignee);
      if (verifyAdded.emptyMsg || !verifyAdded.hasName) {
        keepOnError = true;
        results.push({ assignee, ok: false, reason: "failed to add assignee to 처리경로 목록", verifyAdded });
        break;
      }

      // 6. 담당지정 확인 및 일괄접수 완료 알림창 닫기
      await assigneePage.click('role:link[name="확인"]');
      await sleep(1800);

      for (let attempt = 1; attempt <= 3; attempt++) {
        const tabsNow = await task.tabs();
        if (!tabsNow.some((t) => t.label === batchLabel)) break;
        try {
          await batchPage.acceptDialog();
        } catch {
          // ignore if closing/already closed
        }
        await sleep(1200);
      }

      const tabsEnd = await task.tabs();
      const stillOpen = tabsEnd.filter((t) => t.openedBy === "agent").map((t) => ({ label: t.label, title: t.title }));
      if (stillOpen.length > 0) {
        keepOnError = true;
        results.push({ assignee, ok: false, reason: "popup remained open", stillOpen });
        break;
      }

      results.push({
        assignee,
        ok: true,
        count: checkRes.matched.length,
        docnos: checkRes.matched.map((m) => m.docno),
        docs: checkRes.matched,
        originalAssignee: batch.originalAssignee || assignee,
        substitute: Boolean(batch.substitute),
        note: batch.note || "",
      });

      // 7. 다음 묶음 전 접수대기함 새로고침
      await p2.click('role:link[name="접수대기함 :"]');
      await sleep(1800);
    }

    // 최종 잔여 목록 조회
    const remaining = await p2.evaluate(() => {
      const iframe = Array.from(document.querySelectorAll("iframe")).find(
        (f) => f.title === "업무영역" || (f.src || "").includes("act_wil")
      );
      if (!iframe || !iframe.contentDocument) return { error: "no act_wil iframe" };
      const doc = iframe.contentDocument;
      const rows = Array.from(doc.querySelectorAll("table tr"))
        .filter((tr) => tr.querySelector('input[type="checkbox"]') && tr.querySelectorAll("td").length >= 6)
        .map((tr) => {
          const tds = Array.from(tr.querySelectorAll("td")).map((td) =>
            td.textContent.replace(/\s+/g, " ").trim()
          );
          return { date: tds[1], docno: tds[2], title: tds[3], sender: tds[4] };
        });
      return { count: rows.length, rows };
    });

    // 성공 건 자동 로그 누적 (receipt_log.csv)
    const logEntries = [];
    for (const r of results) {
      if (r.ok && Array.isArray(r.docs)) {
        for (const d of r.docs) {
          logEntries.push({
            docno: d.docno,
            title: d.title,
            sender: d.sender || "",
            originalAssignee: r.originalAssignee || r.assignee,
            assignee: r.assignee,
            substitute: r.substitute,
            note: r.note || "",
          });
        }
      }
    }
    const logResult = await appendReceiptLog(logEntries, logPath);

    return { results, remaining, logResult };
  } finally {
    if (keepOnError) {
      const tabs = await task.tabs();
      const agentLabels = tabs.filter((t) => t.openedBy === "agent").map((t) => t.label);
      await task.finish({ keep: agentLabels });
    } else {
      await task.finish({ keep: [] });
    }
  }
}
