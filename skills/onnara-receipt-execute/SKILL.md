---
name: onnara-receipt-execute
description: 사용자가 /온나라접수실행, /onnara-receipt-execute, $온나라접수실행, $onnara-receipt-execute 또는 승인된 온나라 문서의 실제 일괄접수 실행을 요청할 때 사용한다. 반드시 사전 사용자 승인이 완료된 문서번호 목록만 담당자별로 묶어 일괄접수하고 결과를 검증한다.
---

# 온나라접수실행 (`onnara-receipt-execute`)

사용자가 확인·승인한 배정안을 온나라 `접수대기함`에서 **담당자별 묶음 `일괄접수`로 안전하게 실행**하고 결과를 검증하는 실행 전용 스킬이다.

> **필수 승인 게이트**: 확정된 배정안(`담당자 → 문서번호[]`)과 사용자 승인 없이 단독 실행하지 않는다. 아직 분류·승인이 안 됐다면 먼저 `/온나라접수분류` (`onnara-receipt-classify`)를 안내한다.

## 핵심 안전장치 (변경 금지)
1. **담당자별 묶음 처리**: 1건씩 접수하지 않고 동일 담당자 문서를 한 번에 체크해 `일괄접수`한다.
2. **`문서번호` 정확 매칭**: 작업 도중 새 공문이 유입되어 행 순서가 밀려도 지정된 `문서번호`만 체크한다. 신규 유입 문서와 제외 건은 절대 건드리지 않는다.
3. **신뢰 클릭 + 단일 행 정확 매칭**: `일괄접수` → `담당지정` 팝업은 반드시 신뢰 클릭(`page.click`)으로 열고, `업무담당자지정` 목록에서 행 경계를 넘지 않는 단일 행 매칭으로 담당자를 선택한다.
4. **사전·사후 검증**: 하단 `처리경로 목록`에 정확한 담당자 이름이 추가됐는지 확인 후 `확인`을 누르고, 완료 알림창을 닫은 뒤 `접수대기함`을 새로고침해 잔여 문서를 확인한다.
5. **제어권 반환**: 완료(또는 중단) 시 반드시 `task.finish({ keep: [] })`로 브라우저 제어권을 반환한다(오류 팝업 확인이 필요한 경우에만 해당 팝업 유지).

## 실행 절차

### 1단계: 실행할 `batches` JSON 확정
- 대화에서 사용자가 최종 승인한 내용대로 묶음을 구성한다(제외 건·이송 보류 건 제외, 연가자 업무별 대직자 반영).
- 로그 추적을 위해 대직 건은 `originalAssignee`, `substitute: true`, `note`를 함께 적는다:
  ```js
  const batches = [
    { assignee: "대직자A", originalAssignee: "담당자A", substitute: true, note: "연가 대직", docnos: ["문서번호-1", "문서번호-2"] },
    { assignee: "담당자B", docnos: ["문서번호-3"] },
  ];
  ```
- 실행 중 새로 언급된 오늘 부재자는 `%USERPROFILE%\.config\onnara-receipt\today_absences.json`에 저장·갱신할 수 있다.

### 2단계: 실행 스크립트 작성 및 실행
- 현재 대화의 `scratch` 폴더에 임시 러너 `.mjs` 파일을 만들어 공용 스크립트 `batch_receive.mjs`를 호출한다(`<global_skills_dir>`는 `~/.gemini/config/skills`, `~/.codex/skills`, `~/.claude/skills` 중 현재 에이전트 경로):
  ```js
  import { runBatchReceive } from "file:///<global_skills_dir>/onnara-receipt-execute/scripts/batch_receive.mjs";

  const batches = [
    // 승인된 담당자별 묶음
  ];
  const output = await runBatchReceive(batches, { taskSpaceId: 0 });
  console.log(JSON.stringify(output, null, 2));
  ```
- PowerShell 실행 (`BypassSandbox: true` 필요):
  ```powershell
  ego-browser nodejs -e "await import('file:///.../run_receive.mjs')"
  ```

### 3단계: 결과 보고
1. **접수 완료 내역 표**: `접수자 | 건수 | 문서번호 | 비고(대직 여부 등)`
2. **자동 로그 저장 안내**: `runBatchReceive()`가 성공 건을 `%USERPROFILE%\.config\onnara-receipt\receipt_log.csv` (UTF-8 BOM, 엑셀 호환)에 자동 누적한다. 보고 시 저장 건수(`logResult.logged`)와 경로를 함께 적는다.
3. **현재 `접수대기함` 잔여 목록**: 제외 건과 작업 중 새로 수신된 문서를 구분해 안내한다.
4. **신규·수정 규칙 즉시 학습 제안**: `[확인필요]`였거나 사용자가 추천과 다르게 지정해 접수한 신규 업무 건이 있으면, 다음부터 자동 분류되도록 `%USERPROFILE%\.config\onnara-receipt\routing_rules.md`의 **`수동 추가(신규·예외 업무) 규칙`** 섹션에 1줄 추가할지 물어본다.
5. 오류가 발생한 묶음이 있으면 어떤 묶음까지 성공했고 어디서 멈췄는지 명확히 보고한다.

## 스킬 수정 시 공통·부서고유 분리 및 다중 에이전트 동기화 규칙 (필수)

앞으로 이 스킬에 규칙·로직을 추가하거나 수정할 때는 **반드시 먼저 공통 내용인지, 부서 고유 내용인지 판별해 저장 위치를 분리**한다.

1. **공통 내용 (스킬 폴더 · Git 저장소 반영):**
   - 대상: 온나라 UI 동작, 본문/관련문서번호 추출, 문서등록대장 역추적, 일괄접수 절차·안전장치, 통계/문서 파싱 등 **어느 기관·부서에서도 공통으로 쓸 수 있는 기능과 절차**.
   - 원칙: 특정 부서명·기관명·지역명·직원명·내부 IP를 절대 하드코딩하지 않고, 탭 제목·설정 파일에서 자동 감지하거나 매개변수화한다.
   - 다중 에이전트 동기화: Antigravity · Codex · Claude Code 중 어느 에이전트에서 수정하든, PC에 존재하는 나머지 전역 스킬 폴더에도 즉시 동일하게 동기화한다:
     - Antigravity: `~/.gemini/config/skills/onnara-receipt-execute/`
     - Codex: `~/.codex/skills/onnara-receipt-execute/`
     - Claude Code: `~/.claude/skills/onnara-receipt-execute/`
2. **부서 고유 내용 (로컬 전용, 스킬 폴더·Git 반영 금지):**
   - 대상: 특정 발신처/키워드별 담당자 매핑, 수동 추가 예외 규칙, 당일 부재자·대직자 지정, 열람용 사본 경로 등 **특정 부서에만 해당하는 데이터**.
   - 저장 위치: `%USERPROFILE%\.config\onnara-receipt\` (`routing_rules.md`, `today_absences.json`, `settings.json`, `receipt_log.csv`)에만 저장하며, 모든 에이전트가 이 경로를 공통 참조한다.
3. **혼합 요청 처리:**
   - 한 요청에 공통 로직과 부서 고유 사례가 함께 포함된 경우, **① 일반화된 절차·스크립트만 공통 스킬에 반영**하고 **② 특정 부서·담당자 매핑은 로컬 `routing_rules.md`에만 분리 저장**한다.
