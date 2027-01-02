import argparse
import json
import os
import hashlib
import re
import shutil
import tempfile
from pathlib import Path

BASE = Path.home() / "PDFtoMD"
VAULT = Path.home() / "Obsidian"
DONE = "★ 노트화 완료"


def check(ok, message):
    if not ok:
        raise ValueError(str(message))


def regular(p):
    check(not p.is_symlink() and not p.is_junction(), f"링크 발견 {p}")
    check(p.is_dir() or p.is_file(), p)


def inventory(root):
    result = {}
    def visit(p):
        regular(p)
        key = p.relative_to(root).as_posix()
        if p.is_dir():
            result[key] = None
            for child in p.iterdir():
                visit(child)
        else:
            result[key] = p.stat().st_size
    for item in root.iterdir():
        visit(item)
    return result


def digest(p):
    with p.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def verify(src, dst, selected):
    check(inventory(dst) == selected, f"경로 또는 크기 불일치 {dst}")
    for key, size in selected.items():
        if size is not None:
            check(digest(src / key) == digest(dst / key), f"SHA-256 불일치 {key}")


CONFIG = Path(__file__).resolve().parent.parent / "destinations.json"


def defaults():
    data = {"base": str(BASE), "copy": str(VAULT), "archive": str(BASE / DONE)}
    if CONFIG.exists():
        regular(CONFIG)
        data.update(json.loads(CONFIG.read_text(encoding="utf-8-sig")))
    return data


def finalize(book, approval=None, copy_to=None, archive_to=None, remember=()):
    current = defaults()
    base = Path(current["base"])
    vault = Path(copy_to or current["copy"])
    archive = Path(archive_to or current["archive"])
    check(vault.is_absolute() and archive.is_absolute(), "대상은 절대 경로로 지정")
    check(os.name == "nt", "Windows 전용")
    check(not ("copy" in remember and not copy_to or "archive" in remember and not archive_to),
          "저장할 경로를 명시하세요")
    src = Path(book)
    if not src.is_absolute():
        check(len(src.parts) == 1, "책 폴더명 또는 절대 경로 필요")
        src = base / src
    for folder in (vault, archive, src):
        regular(folder)
        check(folder.is_dir() and folder.resolve(strict=True) == folder, folder)
    src = src.resolve(strict=True)
    check(src.name and src not in (base, base / DONE, VAULT, Path(current["archive"]), Path(current["copy"])), "책 폴더 지정 필요")
    check(vault != archive and not any(p.is_relative_to(src) for p in (vault, archive, CONFIG)), "경로 중첩")
    check(src.stat().st_dev == archive.stat().st_dev, "원본과 같은 볼륨의 보관 폴더 필요")
    dst, saved = vault / src.name, archive / src.name
    for p in (dst, saved):
        check(not (p.exists() or p.is_symlink() or p.is_junction()), f"이미 존재 {p}")
    before = inventory(src)
    notes = sorted(k for k, v in before.items() if v is not None and
                   re.fullmatch(r"[0-9]{3,}_[^/]+\.md", k, re.I))
    check(notes and sorted(int(k.split('_', 1)[0]) for k in notes) ==
          list(range(1, len(notes)+1)), "노트 없음 또는 번호 중복·누락")
    check(all(before[k] for k in notes), "빈 노트 발견")
    check((src / "assets").is_dir(), "assets 폴더 없음")
    selected = {k: v for k, v in before.items()
                if k in notes or k == "assets" or k.startswith("assets/")}
    count = sum(v is not None for v in selected.values())
    print(f"원본 {src}\n복사 {dst}\n보관 {saved}\n노트 {len(notes)}개, assets 파일 {count-len(notes)}개")
    print("복사 제외", [k for k in before if "/" not in k and k not in selected])
    updated = current.copy()
    for field in remember:
        updated[field] = str({"copy": vault, "archive": archive}[field])
    print("기본값 변경 항목", sorted(remember), "실행 후 기본값", updated)
    plan = [str(src), str(dst), str(saved), current, updated, sorted(remember), before]
    token = hashlib.sha256(json.dumps(plan, sort_keys=True).encode()).hexdigest()
    if approval is None:
        print("미리보기 코드", token)
        return token
    check(approval == token, "계획 불일치. 다시 미리보기 후 승인 필요")
    stage = Path(tempfile.mkdtemp(dir=vault, prefix=".pdftomd-"))
    print("임시 경로", stage, flush=True)
    for note in notes:
        shutil.copy2(src / note, stage / note)
    shutil.copytree(src / "assets", stage / "assets", symlinks=True)
    check(inventory(stage) == selected, "임시 복사 목록 불일치")
    verify(src, stage, selected)
    # Windows rename refuses an existing target and never falls back to copy/delete.
    stage.rename(dst)
    verify(src, dst, selected)
    check(inventory(src) == before, "작업 중 원본 변경")
    print(f"SHA-256 일치 {count}개", flush=True)
    src.rename(saved)
    check(not src.exists() and inventory(saved) == before, f"이동 후 확인 필요 {saved}")
    print("보관 완료", sum(v is not None for v in before.values()), "파일", flush=True)
    if remember:
        check(defaults() == current, "기본값이 변경되어 저장 중단")
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=CONFIG.parent, delete=False) as f:
            json.dump(updated, f, ensure_ascii=False, indent=2)
        Path(f.name).replace(CONFIG)
        print("기본값 저장 완료")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("book", nargs="?")
    parser.add_argument("--copy-to")
    parser.add_argument("--archive-to")
    parser.add_argument("--remember", action="append", choices=["copy", "archive"], default=[])
    parser.add_argument("--approved-plan")
    args = parser.parse_args()
    if not args.book:
        parser.print_usage()
        print("현재 기본값", defaults())
    else:
        finalize(args.book, args.approved_plan, args.copy_to, args.archive_to, args.remember)
