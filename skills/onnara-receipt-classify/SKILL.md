---
name: onnara-receipt-classify
description: 사용자가 /온나라접수분류, /onnara-receipt-classify, $온나라접수분류, $onnara-receipt-classify 또는 온나라 접수대기함 분류·배정 제안을 요청할 때 사용한다. 현재 열린 ego-browser 온나라 창의 접수대기함을 읽기 전용으로 조회하고 최신 규칙(routing_rules.md)과 업무별 대직자 매트릭스를 적용해 승인용 배정표를 제시한다. 실제 접수 버튼은 절대 누르지 않는다.
---

# 온나라접수분류 (`onnara-receipt-classify`)

온나라 `접수대기함`의 미접수 문서를 읽어와, **누구에게 접수(또는 이송)할지 판단해 승인용 표로 제안**하는 읽기 전용 스킬이다.

> **안전 경계**: 이 스킬은 **조회와 분류 제안만** 수행한다. 실제 접수·일괄접수·이송 버튼은 절대 누르지 않는다. 실행은 사용자 승인 후 `/온나라접수실행` (`onnara-receipt-execute`) 스킬로 진행한다.

## 실행 절차

### 1단계: 현재 `접수대기함` 조회
- `ego-browser`를 통해 현재 열려 있는 온나라 창의 `접수대기함` 전체 목록을 가져온다.
- 전역 스킬 폴더(`<global_skills_dir>`)는 에이전트별로 다음과 같다:
  - Antigravity: `~/.gemini/config/skills/`
  - Codex: `~/.codex/skills/`
  - Claude Code: `~/.claude/skills/`
- PowerShell 실행 예시 (`BypassSandbox: true` 필요):
  ```powershell
  ego-browser nodejs -e "await import('file:///<global_skills_dir>/onnara-receipt-classify/scripts/fetch_queue.mjs')"
  ```
- 스크립트가 자동으로 브라우저 제어권을 반환(`task.finish({ keep: [] })`)한다.

### 2단계: 최신 배정 규칙 · 당일 부재자 · 설정 파일 읽기
- 아래 로컬 파일을 순서대로 확인한다:
  1. **배정 규칙 (1순위):** `%USERPROFILE%\.config\onnara-receipt\routing_rules.md` *(없으면 `<global_skills_dir>/onnara-receipt-rules/references/routing_rules.md`, 둘 다 없으면 `/온나라접수규칙` 먼저 안내)*
  2. **당일 부재자 메모리 (선택):** `%USERPROFILE%\.config\onnara-receipt\today_absences.json`
     - `date`가 **오늘 날짜(`YYYY-MM-DD`)와 일치하면** 등록된 부재자를 자동 적용하고 결과 상단에 `"오늘 등록된 부재자: ..."`를 표시한다.
     - 날짜가 다르면 만료된 기록으로 간주해 무시한다.
     - 이번 대화에서 사용자가 새로 부재자(연가·출장·교육 등)를 알려주면 `today_absences.json`에 오늘 날짜로 저장·갱신해 같은 날 재호출 시 자동으로 쓰이게 한다.
  3. **현행화 주기·정기인사 설정 (선택):** `%USERPROFILE%\.config\onnara-receipt\settings.json`
     - `sync_cycle_months`(예: `3`)와 `regular_transfer_months`(예: `[1, 7]`)를 `routing_rules.md`의 `최종 현행화 기준` 날짜와 비교한다.
     - 주기가 지났거나 정기인사 월인데 이번 달 현행화 이력이 없으면, 분류표 하단에 `"규칙 현행화(/온나라접수규칙) 권장 시점입니다."`라고 1줄 안내한다.

### 3단계: 우선순위 규칙 적용 및 업무별 대직자 매칭
1. **최우선 (`수동 추가(신규·예외 업무) 규칙`):** `routing_rules.md` 하단에 사용자가 즉시 학습시켜 둔 수동 규칙이 있으면 가장 먼저 적용한다.
2. **0순위 (`[이송 검토]`):** 과거 `상태 = 이송` 비율이 높은 발신처·유형은 `[이송 검토]`로 분리 표시하고 과거 이송 처리자(서무담당 등)를 안내한다.
3. **관련 문서번호 원 발송자 역추적 (회신·제출·경합·`[확인필요]` 건 최우선):**
   - 회신·제출·결과보고 성격의 공문 중 `[확인필요]`이거나 담당자 경합이 발생하는 건은 **반드시 본문의 `관련: ... <우리부서>-<문서번호>(<일자>)`를 먼저 확인**한다(읽기 전용, `BypassSandbox: true`, 접수·이송 버튼 클릭 금지).
   - `trace_related.mjs`가 본문(`DFT14:content.xml` 우선 추출, 팝업 미오픈)에서 우리 부서 생산 문서번호를 추출한 뒤, `문서등록대장(구분=생산, 검색키=문서번호)`에서 해당 번호를 조회해 **`보고자`(원 기안·발송 담당자)**를 반환한다.
   - 원 발송자가 확인되면 일반 키워드·관할 추론보다 **우선**하여 해당 `보고자`를 추천 담당자(정)로 배정하고, `근거` 칸에 `관련문서(<부서-번호>) 발송자 <보고자> 회신` 형식으로 기재한다.
   - 호출 예시:
     ```js
     import { traceRelatedAuthors } from "file:///<global_skills_dir>/onnara-receipt-classify/scripts/trace_related.mjs";
     console.log(JSON.stringify(await traceRelatedAuthors(["<문서번호1>", "<문서번호2>"]), null, 2));
     ```
4. **1순위:** 고특화 업무 키워드 및 전담 발신처에 매핑된 공식 담당자(정) 추천.
5. **2순위:** 대상기관·관할 지역별 분기 규칙 적용.
6. **3순위:** 예산·의회·감사·평가·인사·총무·법무·서무 등 공통 행정 담당자 추천.
7. **4순위:** 규칙이 불명확하면 `[확인필요]` 태그를 붙이고 1·2순위 후보를 함께 적는다.

- **`[확인필요]` 건 본문 미리보기 (선택 · 읽기 전용):**
  - 관련 문서번호가 없거나 본문 요지 확인이 필요한 `[확인필요]`·신규 업무 문서는 아래 스크립트로 본문(`DFT14:content.xml`)과 `relatedRefs`를 읽기 전용으로 확인한다(`BypassSandbox: true`, 접수·이송 버튼 클릭 금지):
    ```js
    import { peekDocumentBody } from "file:///<global_skills_dir>/onnara-receipt-classify/scripts/peek_doc.mjs";
    console.log(JSON.stringify(await peekDocumentBody("<문서번호>"), null, 2));
    ```

- **`(제목 + 발신부서)` 조합 판정 필수:**
  - **제목만 보고 판단하지 말고 반드시 `부서`(발신처)를 함께 확인한다.** 같은 제목이라도 팀 내에서 대상기관이나 지역별로 나눠 처리하거나 이송 여부가 달라질 수 있다.
  - `routing_rules.md`의 **동일 제목 · 발신처(부서)별 분기 규칙** 섹션을 우선 대조하고, `근거` 칸에 발신처 분기 사유를 간략히 적는다.

- **시계열 담당자 전환(이관) 우선 적용 (필수):**
  - `routing_rules.md`에 **"과거에는 A → `YYYY-MM`부터 B로 전환"** 이력이 기록된 발신처·유사 키워드 문서는 누적 건수와 무관하게 **항상 최신 담당자 B를 추천**한다.
  - 표의 `근거` 칸에 전환 사실을 간략히 병기한다(예: `과거 A → YY.MM부터 B 이관`).

- **업무별 대직자 적용 (필수):**
  - 사용자가 **부재자(연가·출장·교육 등)**를 지정한 경우, 사람 1:1로 단순 치환하지 말고 **`routing_rules.md`의 업무별 세분화 대직자 매트릭스**를 확인해 **해당 문서의 세부 업무에 맞는 대직자**로 바꾼다.
  - 같은 부재자라도 업무별 대직자가 복수이면 후보를 병기해 사용자가 선택할 수 있게 한다.
  - 사용자가 부재자를 말하지 않았다면 표 아래에 `"연가·출장 중인 담당자가 있으면 알려주세요. 업무별 대직자로 바꿔 반영하겠습니다."`라고 안내한다.

### 4단계: 결과 출력 및 신규 업무 즉시 학습
1. **전체 분류표**: `# | 수신일자 | 문서번호 | 제목 | 발신부서 | 추천 담당자(정) | 업무별 대직자(부) | 근거`
2. **담당자별 묶음 요약**: 실제 일괄접수에 바로 쓸 수 있도록 담당자별 건수와 문서 번호를 묶어 보여준다.
3. **신규·예외 업무 즉시 학습(수동 규칙 누적):** 사용자가 `[확인필요]` 또는 신규 유형 공문에 대해 `"이 업무는 OOO 담당"`이라고 확정·수정해 주면, `/온나라접수규칙` 전체 재분석을 기다리지 않고 `%USERPROFILE%\.config\onnara-receipt\routing_rules.md`의 **`수동 추가(신규·예외 업무) 규칙`** 섹션에 1줄 추가할지 제안(또는 즉시 반영)한다.
4. **승인 요청 안내**: 수정할 항목(부재자·이송 건 제외 등)을 확인한 뒤, 승인하면 `/온나라접수실행` (`onnara-receipt-execute`)으로 담당자별 일괄접수를 실행할 수 있음을 안내한다.

## 스킬 수정 시 공통·부서고유 분리 및 다중 에이전트 동기화 규칙 (필수)

앞으로 이 스킬에 규칙·로직을 추가하거나 수정할 때는 **반드시 먼저 공통 내용인지, 부서 고유 내용인지 판별해 저장 위치를 분리**한다.

1. **공통 내용 (스킬 폴더 · Git 저장소 반영):**
   - 대상: 온나라 UI 동작, 본문/관련문서번호 추출, 문서등록대장 역추적, 일괄접수 절차·안전장치, 통계/문서 파싱 등 **어느 기관·부서에서도 공통으로 쓸 수 있는 기능과 절차**.
   - 원칙: 특정 부서명·기관명·지역명·직원명·내부 IP를 절대 하드코딩하지 않고, 탭 제목·설정 파일에서 자동 감지하거나 매개변수화한다.
   - 다중 에이전트 동기화: Antigravity · Codex · Claude Code 중 어느 에이전트에서 수정하든, PC에 존재하는 나머지 전역 스킬 폴더에도 즉시 동일하게 동기화한다:
     - Antigravity: `~/.gemini/config/skills/onnara-receipt-classify/`
     - Codex: `~/.codex/skills/onnara-receipt-classify/`
     - Claude Code: `~/.claude/skills/onnara-receipt-classify/`
2. **부서 고유 내용 (로컬 전용, 스킬 폴더·Git 반영 금지):**
   - 대상: 특정 발신처/키워드별 담당자 매핑, 수동 추가 예외 규칙, 당일 부재자·대직자 지정, 열람용 사본 경로 등 **특정 부서에만 해당하는 데이터**.
   - 저장 위치: `%USERPROFILE%\.config\onnara-receipt\` (`routing_rules.md`, `today_absences.json`, `settings.json`, `receipt_log.csv`)에만 저장하며, 모든 에이전트가 이 경로를 공통 참조한다.
3. **혼합 요청 처리:**
   - 한 요청에 공통 로직과 부서 고유 사례가 함께 포함된 경우, **① 일반화된 절차·스크립트만 공통 스킬에 반영**하고 **② 특정 부서·담당자 매핑은 로컬 `routing_rules.md`에만 분리 저장**한다.
