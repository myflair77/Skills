# 공통 참조 파일(references) 동기화 스크립트
# task-analysis/references/ 를 기준(Source of Truth)으로 나머지 스킬에 복사합니다.
# 사용법: PowerShell에서 .\tools\sync-refs.ps1 실행

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$src = Join-Path $root "skills\task-analysis\references"

$targets = @(
    @{ Dest = "skills\task-execution\references"; Files = @("onboarding-and-profile.md", "note-protocol.md", "doc-and-naming-rules.md") },
    @{ Dest = "skills\task-archive\references";   Files = @("onboarding-and-profile.md", "note-protocol.md") },
    @{ Dest = "skills\workspace-organize\references"; Files = @("onboarding-and-profile.md", "note-protocol.md") },
    @{ Dest = "skills\work-status\references";    Files = @("onboarding-and-profile.md", "note-protocol.md") }
)

foreach ($t in $targets) {
    $destDir = Join-Path $root $t.Dest
    if (-not (Test-Path $destDir)) {
        New-Item -ItemType Directory -Force -Path $destDir | Out-Null
    }
    foreach ($file in $t.Files) {
        Copy-Item -Path (Join-Path $src $file) -Destination (Join-Path $destDir $file) -Force
        Write-Host "Synced $file -> $($t.Dest)"
    }
}

# workspace-organize/references/work-system-note.md -> work-status/references/
$wsnSrc = Join-Path $root "skills\workspace-organize\references\work-system-note.md"
$wsnDst = Join-Path $root "skills\work-status\references\work-system-note.md"
Copy-Item -Path $wsnSrc -Destination $wsnDst -Force
Write-Host "Synced work-system-note.md -> skills\work-status\references"

Write-Host "All shared references synced successfully."
