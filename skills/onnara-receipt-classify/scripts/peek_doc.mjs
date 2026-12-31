// [확인필요] 문서의 본문 요지 및 관련 문서번호(우리 부서 발송번호)를 읽기 전용으로 추출
// 접수/이송 버튼 클릭 금지, 팝업 미오픈 (내부 fetch 기반)

function escapeRegExp(str) {
  return str.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

function decodeXmlEntities(str) {
  return str
    .replace(/&nbsp;/gi, " ")
    .replace(/&lt;/gi, "<")
    .replace(/&gt;/gi, ">")
    .replace(/&quot;/gi, '"')
    .replace(/&apos;/gi, "'")
    .replace(/&#(\d+);/g, (_, n) => String.fromCharCode(Number(n)))
    .replace(/&#x([0-9a-fA-F]+);/g, (_, h) => String.fromCharCode(parseInt(h, 16)))
    .replace(/&amp;/gi, "&");
}

export async function resolveMyDept(tabTitle = "", explicitDept = null) {
  if (explicitDept && String(explicitDept).trim()) {
    return String(explicitDept).trim();
  }
  // 2순위: 온나라 탭 제목("온나라 문서/<사용자>/<부서명>")에서 자동 추출
  if (tabTitle && tabTitle.includes("/")) {
    const candidate = tabTitle.split("/").pop().trim();
    if (candidate && !candidate.includes("온나라")) {
      return candidate;
    }
  }
  // 3순위: 로컬 설정(settings.json의 my_dept) 또는 routing_rules.md 제목에서 추출
  try {
    const fs = await import("node:fs/promises");
    const path = await import("node:path");
    const os = await import("node:os");
    const baseDir = path.join(os.homedir(), ".config", "onnara-receipt");
    try {
      const settingsRaw = await fs.readFile(path.join(baseDir, "settings.json"), "utf8");
      const settings = JSON.parse(settingsRaw);
      if (settings.my_dept && String(settings.my_dept).trim()) {
        return String(settings.my_dept).trim();
      }
    } catch {
      // ignore missing/invalid settings.json
    }
    try {
      const rulesRaw = await fs.readFile(path.join(baseDir, "routing_rules.md"), "utf8");
      const m = rulesRaw.match(/^#\s+(.+?)\s+온나라\s+접수/m);
      if (m && m[1].trim()) return m[1].trim();
    } catch {
      // ignore missing routing_rules.md
    }
  } catch {
    // ignore fs/os error
  }
  return null;
}

export function extractTextFromPubdocXml(xml) {
  if (!xml) return "";
  const cleaned = xml.replace(/<!DOCTYPE[\s\S]*?\]>/gi, "");
  const withBreaks = cleaned
    .replace(/<\s*br\s*\/?\s*>/gi, "\n")
    .replace(/<\/\s*(?:p|div|tr|li|h[1-6])\s*>/gi, "\n");
  const stripped = withBreaks.replace(/<[^>]+>/g, " ");
  return decodeXmlEntities(stripped)
    .replace(/[ \t\r]+/g, " ")
    .replace(/\n\s+/g, "\n")
    .replace(/\n{3,}/g, "\n\n")
    .trim();
}

export function extractRelatedRefs(text, myDept = null) {
  if (!text || !myDept || !String(myDept).trim()) return [];
  const deptName = String(myDept).trim();
  const deptRe = new RegExp(
    `(?:[가-힣道市郡區廳部處院]+\\s+)?${escapeRegExp(deptName)}\\s*-\\s*(\\d+)(?:\\s*\\(\\s*(\\d{4})\\s*\\.\\s*(\\d{1,2})\\s*\\.\\s*(\\d{1,2})\\s*\\.?\\s*\\))?`,
    "g"
  );
  const seen = new Set();
  const refs = [];
  let m;
  while ((m = deptRe.exec(text)) !== null) {
    const number = m[1];
    if (seen.has(number)) continue;
    seen.add(number);
    const date = m[2]
      ? `${m[2]}.${String(m[3]).padStart(2, "0")}.${String(m[4]).padStart(2, "0")}`
      : null;
    refs.push({
      dept: deptName,
      number,
      date,
      raw: m[0].replace(/\s+/g, " ").trim(),
    });
  }
  return refs;
}

export async function extractBodyFromCurrentPage(
  page,
  docno,
  { maxChars = 1500, myDept = null } = {}
) {
  const fetched = await page.evaluate(async (targetDocno) => {
    const iframe = Array.from(document.querySelectorAll("iframe")).find(
      (f) => f.title === "업무영역" || (f.src || "").includes("act_wil")
    );
    if (!iframe || !iframe.contentDocument) {
      return { error: "접수대기함 업무영역 iframe을 찾지 못했습니다." };
    }
    const doc = iframe.contentDocument;
    const rows = Array.from(doc.querySelectorAll("table tr")).filter(
      (tr) => tr.querySelector('input[type="checkbox"]') && tr.querySelectorAll("td").length >= 6
    );
    let targetRow = null;
    let rowInfo = null;
    for (const tr of rows) {
      const tds = tr.querySelectorAll("td");
      const dno = tds[2].textContent.replace(/\s+/g, " ").trim();
      if (dno === targetDocno) {
        targetRow = tr;
        rowInfo = {
          docno: dno,
          title: tds[3].textContent.replace(/\s+/g, " ").trim(),
          sender: tds[4].textContent.replace(/\s+/g, " ").trim(),
        };
        break;
      }
    }
    if (!targetRow) {
      return { error: "접수대기함에서 해당 문서번호를 찾지 못했습니다." };
    }

    const fontEl = targetRow.querySelector('td.left font[onclick*="viewDoc"]');
    const onclick = fontEl?.getAttribute("onclick") || "";
    const args = [...onclick.matchAll(/'([^']*)'/g)].map((m) => m[1]);
    if (args.length < 12) {
      return { ...rowInfo, error: "viewDoc 파라미터를 파싱하지 못했습니다." };
    }

    const body = new URLSearchParams({
      enfdocid: args[0],
      setcardflag: args[3],
      distributeflag: args[4],
      paperdocflag: args[2],
      docstatus: args[5],
      enfgubun: args[6],
      actergubun: args[7],
      systemtype: args[8],
      convbodyflag: args[9],
      firstreadid: args[10],
      relaytype: args[11],
      nodrmflag: "Y",
      procgb: "accept",
      nextcmd: "act_wil",
      popupflag: "Y",
      pagenum: "1",
      searchkey: "",
      searchtext: "",
      recvsday: "",
      recveday: "",
      istotal: "",
    });

    const res = await iframe.contentWindow.fetch("/bms/dctenf/BmsDctEnfReceiptCardDetail.do", {
      method: "POST",
      body,
    });
    const html = await res.text();

    // Parse balanced JSON array for bmsDctCommFileList
    let files = [];
    const idx = html.indexOf("bmsDctCommFileList");
    if (idx >= 0) {
      const startArr = html.indexOf("[", idx);
      if (startArr >= 0) {
        let depth = 0;
        let inStr = false;
        let esc = false;
        let endArr = -1;
        for (let i = startArr; i < html.length; i++) {
          const ch = html[i];
          if (esc) {
            esc = false;
            continue;
          }
          if (ch === "\\") {
            esc = true;
            continue;
          }
          if (ch === '"') {
            inStr = !inStr;
            continue;
          }
          if (inStr) continue;
          if (ch === "[") depth++;
          else if (ch === "]") {
            depth--;
            if (depth === 0) {
              endArr = i + 1;
              break;
            }
          }
        }
        if (endArr > startArr) {
          try {
            files = JSON.parse(html.slice(startArr, endArr));
          } catch {
            files = [];
          }
        }
      }
    }

    const fetchCommFileText = async (fileObj) => {
      const url =
        "/bms/dctenf/Document.pdf?sFileName=" +
        encodeURIComponent(fileObj.sfilename) +
        "&docTitle=" +
        encodeURIComponent(fileObj.filetitle || "doc") +
        "&transFlag=N&readrangetype=DDEP3&readlimittype=null&protectflag=N&readlimitdate=null&docid=" +
        encodeURIComponent(fileObj.docid);
      const r = await iframe.contentWindow.fetch(url);
      if (!r.ok) return null;
      return await r.text();
    };

    const xmlFile =
      files.find((x) => x.filegubun === "DFT14") ||
      files.find((x) => (x.filetitle || "").toLowerCase() === "content.xml");
    let rawXml = null;
    let source = null;
    if (xmlFile && xmlFile.sfilename) {
      rawXml = await fetchCommFileText(xmlFile);
      source = "DFT14:content.xml";
    }

    const pdfFile =
      files.find((x) => x.filegubun === "DFT50") ||
      files.find((x) => x.filegubun === "DFT61");

    return {
      ...rowInfo,
      source,
      rawXml,
      hasPdf: Boolean(pdfFile && pdfFile.sfilename),
      pdfMeta: pdfFile
        ? {
            docid: pdfFile.docid,
            sfilename: pdfFile.sfilename,
            filetitle: pdfFile.filetitle,
            filegubun: pdfFile.filegubun,
          }
        : null,
      files: files.map((x) => ({
        filegubun: x.filegubun,
        filetitle: x.filetitle,
        filesize: x.filesize,
      })),
    };
  }, docno);

  if (fetched.error) {
    return { docno, ...fetched, relatedRefs: [] };
  }

  const resolvedDept = await resolveMyDept("", myDept);
  const bodyText = fetched.rawXml ? extractTextFromPubdocXml(fetched.rawXml) : "";
  const relatedRefs = extractRelatedRefs(bodyText, resolvedDept);

  return {
    docno: fetched.docno,
    title: fetched.title,
    sender: fetched.sender,
    source: fetched.source || (fetched.hasPdf ? "DFT50:pdf_only" : "none"),
    excerpt: bodyText.slice(0, maxChars),
    truncated: bodyText.length > maxChars,
    myDept: resolvedDept,
    relatedRefs,
    hasPdf: fetched.hasPdf,
    pdfMeta: fetched.pdfMeta,
    files: fetched.files,
  };
}

export async function peekDocumentBody(
  docno,
  { taskSpaceId = 0, maxChars = 1500, myDept = null } = {}
) {
  if (!docno) {
    throw new Error("확인할 문서번호(docno)가 필요합니다.");
  }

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

  try {
    const tabs = await task.tabs();
    const onnaraTab = tabs.find((t) => (t.title || "").includes("온나라"));
    if (!onnaraTab) throw new Error("온나라 문서 탭을 찾지 못했습니다.");
    const page = onnaraTab.label ? task.page(onnaraTab.label) : task.userPage();
    const resolvedDept = await resolveMyDept(onnaraTab.title || "", myDept);

    return await extractBodyFromCurrentPage(page, docno, { maxChars, myDept: resolvedDept });
  } finally {
    await task.finish({ keep: [] });
  }
}
