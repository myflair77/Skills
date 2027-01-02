# Skills

Codex, Antigravity, Claude Code 등 AI 에이전트에서 사용하는 개인·팀 업무용 스킬 모음 저장소입니다.  
모든 스킬은 `skills/<스킬명>` 구조로 관리하며, 각 사용자가 자신의 PC와 업무 방식에 맞게 커스터마이징해 사용할 수 있습니다.

## 스킬 목록

| 스킬 | 호출명 | 용도 |
|---|---|---|
| [pdftomd](skills/pdftomd) | `$pdftomd` | 원문 구조와 의미를 보존해 PDF를 주제별 Markdown·Obsidian 노트로 변환·검수 |
| [pdftomd-audit](skills/pdftomd-audit) | `$pdftomd-audit` | 하나 또는 여러 도서 폴더의 분할 노트 속성·분류 예외 점검, 승인된 속성 수정과 보고서 작성 (pdftomd와 함께 설치) |
| [pdftomd-finalize](skills/pdftomd-finalize) | `$pdftomd-finalize` | 도서 자동 탐색과 전체·일부 선택, 노트 단독 복사, 기존 복사본 SHA-256 대조, 불일치 시 우선본 선택·승인 후 백업 및 동기화, 원본 보관 (Windows, Python 3.12 이상) |
| [workspace-organize](skills/workspace-organize) | `$workspace-organize` / `/업무정리` | PC·전임자 폴더를 먼저 스캔해 업무 영역을 추론하고, 맞춤형 폴더 체계 설계·안전 이주 및 프로필 연동 |
| [task-analysis](skills/task-analysis) | `$task-analysis` / `/작업분석` | 업무 폴더·자료를 분석해 근거 있는 우선순위별 할 일·실행 명세 정리 및 작업 노트 작성 |
| [task-execution](skills/task-execution) | `$task-execution` / `/작업처리` | 참고 파일 보호·원본 서식 보존 원칙으로 확정된 업무를 실행·검증하고 작업 노트 갱신 |
| [task-archive](skills/task-archive) | `$task-archive` / `/작업정리` | Inbox의 완료된 태스크 폴더를 적절한 아카이브 위치로 추천·이동하고 작업 노트의 모든 경로 링크 일괄 갱신 |
| [work-status](skills/work-status) *(보조)* | `$work-status` / `/업무현황` | *(선택·보조)* 작업 노트·Inbox·업무 폴더를 전체 점검해 `업무현황(YYMMDD).md`를 현행화하고 마감 브리핑·인수인계 보강 제안 |
| [onnara-receipt-classify](skills/onnara-receipt-classify) | `$onnara-receipt-classify` / `/온나라접수분류` | *(ego-browser 기반)* 온나라 접수대기함을 읽기 전용 조회하고 `(제목 + 발신부서)`·이관 추이·업무별 대직자 매트릭스로 배정표 제안 |
| [onnara-receipt-execute](skills/onnara-receipt-execute) | `$onnara-receipt-execute` / `/온나라접수실행` | 승인된 문서번호 목록만 담당자별로 묶어 안전하게 `일괄접수` 실행 및 사후 검증 |
| [onnara-receipt-rules](skills/onnara-receipt-rules) | `$onnara-receipt-rules` / `/온나라접수규칙` | 최신 공식 업무분장표와 지정 기간(기본 과거 1년) 문서등록대장 CSV를 분석해 로컬 개인 규칙(`%USERPROFILE%\.config\onnara-receipt\routing_rules.md`) 현행화 |

---

## 설치 (채팅창에서 쉽게 설치하기 — 추천)

> **AI 에이전트 공식 다운로드 (Windows)**: [Codex](https://openai.com/ko-KR/codex/) · [Claude(Claude Code 포함)](https://claude.com/ko/download) · [Antigravity 앱](https://antigravity.google/download) *(버튼 캡처와 입문 안내는 [WORKFLOW_GUIDE.md](WORKFLOW_GUIDE.md) 참고)*

터미널 명령어를 몰라도 **사용 중인 AI 에이전트 채팅창에 아래 문장을 그대로 복사·붙여넣기**하면 에이전트가 알아서 설치해 줍니다.

### 1) Codex 채팅창
```text
$skill-installer https://github.com/myflair77/Skills 저장소에서
skills/pdftomd, skills/pdftomd-audit, skills/pdftomd-finalize, skills/workspace-organize, skills/task-analysis,
skills/task-execution, skills/task-archive 스킬을 모두 설치해 줘.
```
*(특정 스킬만 설치하려면 원하는 경로만 지정하세요. 예: `https://github.com/myflair77/Skills/tree/main/skills/task-analysis`)*

### 2) Claude Code 채팅창
```text
https://github.com/myflair77/Skills 저장소에서
skills/workspace-organize, skills/task-analysis,
skills/task-execution, skills/task-archive 네 폴더를
내 Claude Code 전역 스킬 폴더(~/.claude/skills/)에 설치해 줘.
```

### 3) Antigravity 채팅창
```text
https://github.com/myflair77/Skills 저장소에서
skills/workspace-organize, skills/task-analysis,
skills/task-execution, skills/task-archive 네 폴더를
내 Antigravity 전역 스킬 폴더(~/.gemini/config/skills/)에 설치해 줘.
```

> 설치 후 새 채팅창을 열면 바로 사용할 수 있습니다. 목록에 나타나지 않으면 앱을 한 번 재시작하세요.  
> **처음 사용하시는 분**은 [WORKFLOW_GUIDE.md](WORKFLOW_GUIDE.md)의 **에이전트별 입문 안내**를 먼저 보시면 훨씬 쉽게 시작할 수 있습니다.

### (부가) 터미널에서 직접 설치하기

직접 명령어로 설치하려면 저장소를 클론한 뒤 사용 중인 에이전트의 전역 스킬 폴더로 `skills/<스킬명>` 폴더를 복사하면 됩니다.

- **전역 스킬 폴더 위치**: Codex `~/.codex/skills/` · Claude Code `~/.claude/skills/` · Antigravity `~/.gemini/config/skills/`
- **예시 (Windows PowerShell — Antigravity 기준)**:
  ```powershell
  git clone https://github.com/myflair77/Skills.git
  $dest = "$env:USERPROFILE\.gemini\config\skills"
  Copy-Item -Recurse .\Skills\skills\workspace-organize, `
    .\Skills\skills\task-analysis, .\Skills\skills\task-execution, `
    .\Skills\skills\task-archive $dest
  ```
  *(Claude Code는 대상 경로를 `"$env:USERPROFILE\.claude\skills\"`, Codex는 `"$env:USERPROFILE\.codex\skills\"`로 바꾸면 됩니다.)*

---

## 업무·작업 4종 스킬 (`workspace-organize` · `task-analysis` · `task-execution` · `task-archive`) 안내

> 📖 **처음부터 끝까지 따라하는 상세 매뉴얼**: [WORKFLOW_GUIDE.md](WORKFLOW_GUIDE.md) · **발표/공유용 슬라이드**: [WORKFLOW_GUIDE.pptx](WORKFLOW_GUIDE.pptx)에서 0~3단계 전체 과정, 실전 예시, 작업 노트 샘플, 운영 팁을 한눈에 확인할 수 있습니다. 기존 배포본의 ‘폴더정리’는 현재 ‘업무정리’입니다.

![업무·작업 4종 AI 스킬 전체 흐름](docs/images/workflow-overview.jpg)

### 먼저 이해하기: '업무(Work)' vs '작업(Task)'
- **업무(Work)**: 내가 맡은 역할·기능·사업 영역 전체 (예: `01. 운영관리`, `02. OO사업`) → `/업무정리`로 세우는 **상단 고정 폴더 뼈대**(1~2단계)
- **작업(Task)**: 그 업무를 구성하는 개별 공문·요청·과제 조각 (예: `261205 하반기 업무 진행 현황 조사`) → `/작업분석` · `/작업처리`로 수행하고 `/작업정리`로 해당 업무 폴더 **하단에 쌓아두는 개별 폴더**

```text
0. /업무정리 (workspace-organize)
   PC·전임자 스캔 → 업무 뼈대 설계·이주 → 업무현황(YYMMDD).md·profile 연동
1. /작업분석 (task-analysis)
   자료 파악·기존 작업 연결 → 실행 명세 도출 → 작업 노트 생성
2. /작업처리 (task-execution)
   참고 원본 보호·서식 보존 → 문서 작성·검증 → 작업 노트 갱신
3. /작업정리 (task-archive)
   완료 태스크 아카이브 이동 → 노트·역참조 경로 링크 일괄 갱신
```

> **폴더 정리가 처음이거나 전임자 PC를 물려받으셨다면?**  
> 먼저 `/업무정리`로 기존 폴더를 읽기 전용 스캔해 업무 영역과 폴더 뼈대부터 잡아 두세요. 한 번에 끝내려 서두르지 않고 **사용자와 반복 상호작용하며 완성해 가는 방식**으로 동작합니다. 번호 ID(`F01`)나 체크포인트 초안 파일(`folder-plan-draft.md`)로 쉽게 수정하고, 원하는 시점에 멈췄다가 다음 대화에서 이어서 정리할 수 있으며, 삭제 금지·시범 이동·이동 로그 원칙으로 안전하게 이주합니다.

### 내 PC에 맞게 커스터마이징하기 (첫 실행 온보딩)

이 스킬들은 개인·조직마다 다른 설정을 스킬 본문과 분리해 **`~/.config/task-skills/profile.yaml`** (Windows: `%USERPROFILE%\.config\task-skills\profile.yaml`)에 저장합니다.

- **대화형 초기 설정**: 설치 후 처음 실행하면 에이전트가 4가지 간단한 질문(업무 유형, 노트 저장 방식, 폴더명·파일명 규칙, 주로 쓰는 채널)을 통해 본인 PC에 맞는 `profile.yaml`을 자동으로 만들어 줍니다.
- **프리셋 바로 쓰기**: [presets/](presets) 폴더에 업무 유형별 예시 설정이 준비되어 있습니다.
  - [public-admin.yaml](presets/public-admin.yaml) — 공공기관·행정 업무용
  - [corporate.yaml](presets/corporate.yaml) — 일반 기업·팀 협업용
  - [minimal.yaml](presets/minimal.yaml) — 노트 저장 없이 채팅 분석·처리만 가볍게 쓰는 용도
- **쓰면서 나만의 스킬로 진화**: 사용 중 `"내 업무 규칙에 OO 추가해 줘"` 또는 `"작업 스킬 설정 바꿔줘"`라고 말하면 `profile.yaml`의 `custom_rules` 등에 반영되며, 나중에 GitHub에서 스킬을 업데이트해도 개인 설정은 덮어쓰이지 않습니다.

### 추천 워크플로우 가이드 (선택 사항 · 자유 변경 가능)

처음 시작하시는 분을 위한 권장 기본값이며, 본인의 방식이 있다면 온보딩이나 설정 수정으로 자유롭게 바꿀 수 있습니다.

1. **작업 노트 저장 방식 & 추천 뷰어**
   - 작업 노트는 특정 앱에 종속되지 않는 표준 **Markdown**(`.md`)으로 저장되며, 장황하지 않고 5초 안에 현황을 파악할 수 있는 **7개 섹션 구조**(`1. 작업 요약`, `2. 관련 작업과 맥락`, `3. 핵심 내용과 판단 근거`, `4. 할 일과 확인 사항`, `5. 산출물`, `6. 참고 자료`, `7. 처리 이력`)를 사용합니다.
   - **저장 위치 3가지**:
     - `central` *(권장)*: 하나의 지정 폴더에 `<태스크폴더명>.md`로 모아 전체 업무를 한눈에 관리
     - `per-task`: 각 태스크 폴더 안에 `작업노트.md`로 묶어 관리
     - `none`: 노트 저장 없이 채팅으로만 결과 확인
   - **추천 Markdown 뷰어** (작업 노트와 폴더 초안 `.md` 파일을 보기 편하게 열어보는 도구):
     - **Obsidian**: 작업 노트를 한 폴더에 모아 링크·태그·검색으로 관리하려는 분
     - **[MangoMD](https://github.com/myflair77/MangoMD)** *(Windows x64 설치형)*: Obsidian 없이도 별도 로그인이나 볼트 설정 없이 로컬 `.md` 파일을 바로 열고 편집할 수 있는 가벼운 뷰어·편집기입니다. 탐색기 우클릭(`MangoMD로 열기`, `MangoMD로 PDF 변환`), PDF/DOCX/PNG 내보내기, 자동 업데이트를 지원합니다.
       - **다운로드**: https://mangomd.vercel.app 에서 설치 파일을 내려받아 실행하세요. *(신생·미서명 프로그램이라 경고가 뜨면 브라우저에서는 `유지` / `계속`, Windows 설치 화면에서는 `추가 정보` → `실행`을 눌러 진행하세요.)*
2. **추천 폴더명 & 산출물 파일명 규칙**
   - **업무 폴더명**: `YYMMDD <공문·메일 제목 또는 태스크명>` (예: `261205 하반기 업무 진행 현황 조사`) — 시간순 자동 정렬, 원문 제목 검색, 노트·채팅 제목과의 1:1 일치에 유리합니다.
   - **산출물 파일명**: `{원본명}({부서/약칭}) v{버전}({YYMMDD}).{확장자}` (약칭 미지정 시 괄호 생략, 원본과 같은 폴더에 저장) — 원본 서식명을 보존하고 수정 이력을 덮어쓰기 없이 관리합니다.
3. **Inbox 기반 태스크 관리 (`00. Inbox` → `/작업정리`)**
   - 새 공문이나 메일을 받았을 때 보관 폴더를 미리 고민하지 않고, 진행 중인 태스크를 일단 하나의 Inbox 폴더(예: `D:\Example\Inbox`)에 모아 한눈에 관리할 수 있습니다.
   - 업무가 끝나면 `/작업정리` (`$task-archive`)가 완료 여부를 확인해 적절한 아카이브 폴더를 추천하고, 승인 후 폴더를 이동하면서 **작업 노트와 다른 노트의 역참조 경로 링크까지 자동으로 갱신**합니다.
4. **프로젝트 & 채팅창 운영 팁 (업무 = 프로젝트 / 작업 = 채팅창)**
   - **프로젝트는 '업무'별, 채팅창은 '작업'별**: 각 업무 폴더마다 프로젝트를 만들고, 그 안에서 개별 작업마다 새 채팅창을 하나씩 열어 `/작업분석`·`/작업처리`를 진행합니다. (`폴더명 = 작업 노트명 = 채팅창 제목` 1:1 일치)
   - **`00. 전체관리(폴더·작업정리)` 프로젝트 활용**: 처음에는 업무 루트 전체(예: `D:\`)를 지정한 **`00. 전체관리(폴더·작업정리)`** 프로젝트에서 `/업무정리`로 뼈대를 세우고, 이후에는 이 프로젝트를 그대로 **`/작업정리` 전용 프로젝트**로 재활용해 Inbox를 일괄 정리하세요.
   - *(Antigravity 사용자는 코드 편집용 IDE나 터미널용 CLI보다 가볍고 깔끔한 **`Antigravity 앱`(데스크톱 앱)** 설치를 권장합니다. 자세한 프로젝트·채팅창 생성법은 [WORKFLOW_GUIDE.md](WORKFLOW_GUIDE.md) 참고)*

---

## `pdftomd` 안내

PDF를 요약하지 않고 원문 구조와 의미를 보존한 주제별 Markdown·Obsidian 노트로 변환하고 검수하는 스킬입니다.

```text
$pdftomd 이 PDF를 조사하고 분할 방식과 시범 변환을 준비해 줘: <PDF 경로>
```

- 공백 포함 본문 6,000자(참고 범위 4,000~8,000자)를 기본으로 나눕니다. 목차 기준도 선택할 수 있으며, 문단주와 양쪽 페이지에 걸친 그림을 포함한 시범 결과를 확인한 뒤 전체 변환을 진행합니다.
- 실제 작업에는 PDF 읽기·렌더링과 파일 작성이 가능한 실행 환경이 필요합니다. (이 저장소는 관련 프로그램을 자동 설치하지 않습니다.)
- 사용 중 생성되는 `data/recommendation-history.jsonl`은 설치된 스킬 폴더의 개인 데이터이며 Git에서 제외합니다.

---

## 보안 유의사항 및 업데이트

> ⚠️ **보안·개인정보 유의사항**: 이 스킬들은 로컬 문서 내용을 클라우드 AI 모델(OpenAI·Anthropic·Google)로 읽어 분석합니다. **주민등록번호 등 개인정보, 대외비, 비공개 내부 문서**는 소속 기관·회사의 보안 규정을 확인한 뒤 비식별화하거나 분석 대상에서 제외해 주세요.

- 이 저장소에는 각 스킬의 지침 파일(`SKILL.md`, `agents/openai.yaml`, `references/`), 범용 예시 프리셋(`presets/`), 변경 이력([CHANGELOG.md](CHANGELOG.md))만 포함하며, 개인 문서·PDF·변환 노트·로컬 프로필 등 개인 데이터는 포함하지 않습니다.
- **이 4종 업무·작업 스킬은 앞으로도 계속 업데이트될 예정입니다.**
- 업데이트할 때는 에이전트에게 `"스킬 업데이트해 줘"`라고 요청하세요. 바로 덮어쓰지 않고 **변경 내용을 항목별 요약표**(`U1`, `U2`, ...)로 먼저 보여준 뒤 **사용자가 선택한 항목만 선별 업데이트**하며, `~/.config/task-skills/profile.yaml`과 각 스킬의 `data/` 폴더는 그대로 보존됩니다.
