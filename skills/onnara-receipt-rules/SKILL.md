---
name: onnara-receipt-rules
description: 사용자가 /온나라접수규칙, /onnara-receipt-rules, $온나라접수규칙, $onnara-receipt-rules 또는 온나라 접수 규칙 현행화·업무분장표 반영·접수 이력 재분석을 요청할 때 사용한다. 최신 공식 업무분장표와 지정 기간(기본 과거 1년)의 온나라 문서등록대장 CSV를 분석해 시계열 담당자 전환(업무 이관) 추이까지 반영하여 로컬 개인 규칙 파일(routing_rules.md)을 갱신한다.
---

# 온나라접수규칙 (`onnara-receipt-rules`)

인사이동·조직개편·정기 점검 시 **최신 공식 업무분장표**와 **온나라 실제 접수 이력**을 함께 분석해 로컬 개인 규칙 파일(`%USERPROFILE%\.config\onnara-receipt\routing_rules.md`)을 현행화하는 스킬이다.

> **개인정보·부서정보 분리 원칙**: 실제 부서명·담당자명·발신기관 매핑은 스킬 폴더가 아닌 **PC 로컬 전용 경로**(`%USERPROFILE%\.config\onnara-receipt\routing_rules.md`)에만 저장한다. 양식 참고용 템플릿은 [routing_rules.template.md](./references/routing_rules.template.md)를 사용한다.

## 1단계: 입력값 및 개인 설정 확인 (미입력 시 선택형 안내)

사용자가 `/온나라접수규칙` 또는 `/onnara-receipt-rules`만 입력하고 **별도 내용을 지정하지 않았다면**, 바로 브라우저나 파일을 실행하지 말고 아래 안내를 먼저 출력해 선택·피드백을 받는다.

> **온나라 접수 규칙 현행화를 위해 아래 내용을 알려주세요:**
> 1. **온나라 분석 기간** *(기본값: 과거 1년 / 최근 12개월)*
>    - 예: `과거 1년`(기본), `최근 6개월`, `최근 3개월`, 또는 직접 날짜 지정(`2026.01.01 ~ 2026.12.31`)
> 2. **최신 공식 업무분장표 파일 경로** *(선택·권장)*
>    - `.hwpx` / `.docx` / `.xlsx` 등 파일 경로를 지정해 주세요. (생략하면 기존 공식 분장을 유지하고 온나라 이력만 반영합니다.)
> 3. **수동 반영할 특이사항 · 업무별 대직 관행** *(선택)*
>    - 예: 최근 인사이동, 특정 업무에 대한 팀 내 비공식 대직자 관행 등
>
> **(%USERPROFILE%\.config\onnara-receipt\settings.json 미설정 또는 변경 희망 시 추가 선택)**
> 4. **현행화 알림 주기 (선택형):** `1개월` / `3개월 (권장)` / `6개월` / `직접 입력` / `알림 끄기`
> 5. **정기인사 시기 알림 (선택형):** `1월·7월 (권장)` / `2월·8월` / `매년 1월` / `직접 입력(월)` / `사용 안 함`
> 6. **별도 열람용 사본 형식·저장 위치 (선택형 · 복수 선택 가능):**
>    - **형식:** `md` / `xlsx` / `hwpx` / `기타 형식(html, docx, pdf 등 직접 입력)` / `생성 안 함`
>    - **저장 폴더 위치:** 사용자가 직접 열어볼 폴더 경로 (예: `"D:\업무\열람폴더"`) — 피드백 확정 후 매번 자동 업데이트
>
> *(예시: `/온나라접수규칙 과거 1년, "D:\...\업무분장표.hwpx"` 또는 `"기본값으로 진행"`)*

- 사용자가 알림 주기 · 정기인사 시기 · 열람용 파일 경로/형식(`md` / `xlsx` / `hwpx`, 복수 선택 가능)을 결정해 주면 `%USERPROFILE%\.config\onnara-receipt\settings.json`에 저장한다. 열람용 파일명은 기본 **`온나라_접수규칙(YYMMDD)`** 형식으로 하며, **과거 파일을 덮어쓰지 않고 새로 생성**한다:
  ```json
  {
    "sync_cycle_months": 3,
    "regular_transfer_months": [1, 7],
    "export_copy": {
      "enabled": true,
      "dir": "D:\\업무\\열람폴더",
      "filename_pattern": "온나라_접수규칙({YYMMDD})",
      "overwrite": false,
      "formats": ["md", "xlsx", "hwpx"]
    }
  }
  ```

## 2단계: 공식 업무분장표 파싱 (경로 지정 시)
- `.hwpx` 파일이면 [parse_hwpx.py](./scripts/parse_hwpx.py)를 실행해 텍스트와 표를 추출한다:
  ```powershell
  python "<global_skills_dir>\onnara-receipt-rules\scripts\parse_hwpx.py" "<업무분장표.hwpx>" "<출력.txt>"
  ```
- 추출 결과에서 팀별 담당자(정), 공식 담당업무, 공식 `업무대행자`, 지역·기관별 관할표를 확인한다.

## 3단계: 온나라 `문서등록대장` CSV 다운로드
- 사용자가 지정한 기간(기본: 오늘 기준 **과거 1년**)으로 `scratch` 폴더에 짧은 러너 `.mjs`를 작성해 [export_ledger.mjs](./scripts/export_ledger.mjs)를 호출한다(`BypassSandbox: true`):
  ```js
  import { exportLedgerCsv } from "file:///<global_skills_dir>/onnara-receipt-rules/scripts/export_ledger.mjs";

  const res = await exportLedgerCsv({
    startDate: "2026.01.01", // 사용자 지정 시작일 (기본: 오늘-1년)
    endDate: "2026.12.31",   // 사용자 지정 종료일 (기본: 오늘)
    saveDir: "<scratch_dir>/onnara-sync",
    taskSpaceId: 0,
  });
  console.log(JSON.stringify(res, null, 2));
  ```

## 4단계: 교차 분석 실행 (시계열 전환 · 발신처 분기 포함)
- [analyze_rules.py](./scripts/analyze_rules.py)로 다운로드한 CSV를 분석한다:
  ```powershell
  python "<global_skills_dir>\onnara-receipt-rules\scripts\analyze_rules.py" "<다운로드된.csv>" "<분석출력.json>"
  ```
- 확인 항목:
  1. 전체 건수, 월별 추이(신규 투입·전출·업무 이관 감지)
  2. **시계열 담당자 전환(업무 이관) 추이 (`sender_transitions`, `keyword_transitions`):**
     - 동일 발신처·유사 제목 키워드 문서를 **과거에는 A에게 접수하다가 특정 월(`YYYY-MM`)부터 B에게 접수**하는 변화를 자동 검출한다.
     - 누적 건수가 A가 더 많더라도 **최근 전환이 명확하면 현재 담당자 B를 추천 규칙으로 채택**한다.
  3. **동일 제목 · 발신처(부서)별 분기 (`same_title_sender_splits`):**
     - 제목이 같아도 **발신처(부서/시·군/업체)**에 따라 접수대상자가 달라지는 사례를 자동 검출한다.
  4. **`상태 = 이송` 전담 발신처/유형 분리**
  5. 발신처 순도·키워드 적중률
  6. **공식 업무분장 vs 실제 이력 불일치 구간**
  7. **업무별 실무 대직자(부) 후보** (각 도메인 #2/#3 접수자 추출)

## 5단계: 로컬 규칙 파일 백업 · 갱신 및 열람용 사본 업데이트
1. 기존 `%USERPROFILE%\.config\onnara-receipt\routing_rules.md`가 있으면 `routing_rules.prev.md`로 백업한다.
2. [routing_rules.template.md](./references/routing_rules.template.md) 구조에 맞춰 분석 결과와 사용자 수동 반영 사항(업무별 대직 관행 포함)을 반영해 `%USERPROFILE%\.config\onnara-receipt\routing_rules.md`를 갱신한다.
   - **`시계열 담당자 전환(업무 이관) 이력`** 섹션에 `"유형/키워드·발신처 | 과거(A) → 전환월(YYYY-MM) → 현재(B)"`를 기록한다.
   - **`동일 제목 · 발신처(부서)별 분기 규칙`** 섹션에 같은 제목이라도 발신처에 따라 접수자가 갈리는 사례를 기록한다.
   - **`수동 추가(신규·예외 업무) 규칙` 섹션 보존·병합(필수):** 기존 `routing_rules.md`에 사용자가 즉시 학습시켜 둔 수동 규칙이 있으면 **삭제하지 않고 그대로 보존·병합**한다(이미 통계 규칙으로 충분히 흡수된 항목만 사용자에게 정리 여부를 제안).
3. **열람용 사본 새 파일 생성 (설정된 경우, 덮어쓰기 금지):** `settings.json`에 `export_copy.enabled: true`가 설정되어 있으면 `filename_pattern`(`온나라_접수규칙({YYMMDD})`)에 오늘 날짜를 넣어 과거 파일을 **덮어쓰지 않고 새로 생성**한다(동일 날짜 파일이 이미 있으면 `_2`, `_3` 자동 부여).
   - 기본 지원 형식(`md` / `xlsx` / `hwpx`)은 [export_rules_view.py](./scripts/export_rules_view.py)를 사용한다:
     ```powershell
     python "<global_skills_dir>\onnara-receipt-rules\scripts\export_rules_view.py" "%USERPROFILE%\.config\onnara-receipt\routing_rules.md" "<dir>\온나라_접수규칙({YYMMDD}).<ext>" --format <md|xlsx|hwpx>
     ```
   - 사용자가 `기타 형식`(`html`, `docx`, `pdf` 등)을 지정한 경우 `routing_rules.md` 내용을 기준으로 해당 형식으로 변환·저장한다.
4. 변경 요약(분석 기간, 총 건수, **담당자 전환·이관 감지 건**, **동일 제목·발신처 분기 사례**, 원칙-실제 불일치, 업무별 대직 변경점, 백테스트 적중률, 열람용 사본 업데이트 경로)을 사용자에게 보고한다.

## 전역 스킬 다중 에이전트 동기화 규칙 (스킬 수정 시 필수)

- Antigravity · Codex · Claude Code 중 어느 에이전트에서든 이 스킬의 공통 파일(`SKILL.md`, `scripts/*`, `references/*.template.md`)을 수정·추가한 경우, **PC에 존재하는 나머지 에이전트의 전역 스킬 폴더에도 동일한 변경을 즉시 동기화**한다:
  - Antigravity: `~/.gemini/config/skills/onnara-receipt-rules/`
  - Codex: `~/.codex/skills/onnara-receipt-rules/`
  - Claude Code: `~/.claude/skills/onnara-receipt-rules/`
- **부서·개인 고유 정보 분리:** `%USERPROFILE%\.config\onnara-receipt\`의 로컬 파일(`routing_rules.md`, `today_absences.json`, `settings.json`, `receipt_log.csv`)은 모든 에이전트가 공통 참조하므로 복사하지 않으며, 스킬 폴더나 Git 저장소에는 특정 부서명·지역명·직원명을 하드코딩하지 않는다.
