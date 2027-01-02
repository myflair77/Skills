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


def snapshot(root):
    regular(root)
    check(root.is_dir(), f"폴더 아님 {root}")
    return {k: None if size is None else (size, digest(root / k))
            for k, size in inventory(root).items()}


def is_note(key):
    return bool(re.fullmatch(r"[0-9]{3,}_[^/]+\.md", key, re.I))


def content(tree):
    return {k: v for k, v in tree.items()
            if is_note(k) or k == "assets" or k.startswith("assets/")}


def inspect_notes(root, data):
    notes = sorted(k for k in data if is_note(k))
    print(root, "노트", len(notes), "assets 파일",
          sum(v is not None and not is_note(k) for k, v in data.items()))
    if not notes or sorted(int(k.split("_")[0]) for k in notes) != list(range(1, len(notes)+1)):
        return "노트 없음 또는 번호 중복·누락"
    if not all(data[k] and data[k][0] for k in notes) or data.get("assets") is not None:
        return "빈 노트 또는 잘못된 파일 구조"
    if "assets" not in data:
        refs = [k for k in notes if re.search(
            r"assets[/\\]|!\[\[|!\[[^\]]*\]\(|<img\b",
            (root / k).read_text(encoding="utf-8-sig"), re.I)]
        if refs:
            print("경고: assets 없이 첨부 참조가 있음", refs)
    return None


def copy_entries(root, stage, entries):
    for k, value in sorted(entries.items()):
        if value is None:
            (stage / k).mkdir()
        else:
            shutil.copy2(root / k, stage / k)


def absent(path):
    return not os.path.lexists(path)


def replace_tree(source, chosen, target, old, backup):
    # Build the complete replacement before moving any live folder.
    managed = content(old or {})
    keep = {k: v for k, v in (old or {}).items() if k not in managed}
    expected = {**keep, **chosen}
    stage = Path(tempfile.mkdtemp(dir=target.parent, prefix=".pdftomd-"))
    print("임시 경로", stage, flush=True)
    copy_entries(target, stage, keep)
    copy_entries(source, stage, chosen)
    check(snapshot(stage) == expected, "임시본 검증 실패")
    check(content(snapshot(source)) == chosen, "우선본 변경")
    if old is not None:
        check(snapshot(target) == old, "교체 대상 변경")
        backup.parent.mkdir()
        print("교체 전 백업", backup, flush=True)
        target.rename(backup)
    try:
        if old is not None:
            check(snapshot(backup) == old, "백업 검증 실패")
        stage.rename(target)
    except Exception:
        if old is not None and absent(target):
            backup.rename(target)
            print("기존 폴더 복원", target, flush=True)
        raise
    check(snapshot(target) == expected, "교체 결과 검증 실패")
    return expected


CONFIG = Path(__file__).resolve().parent.parent / "destinations.json"


def defaults():
    data = {"base": str(BASE), "copy": str(VAULT), "archive": str(BASE / DONE)}
    if CONFIG.exists():
        regular(CONFIG)
        data.update(json.loads(CONFIG.read_text(encoding="utf-8-sig")))
    return data


def finalize(book, approval=None, copy_to=None, archive_to=None, remember=(), prefer=None):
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
    check(absent(saved), f"이미 보관됨 {saved}")
    check(not any(p.is_relative_to(dst) for p in (src, archive, CONFIG)), "대상 경로 중첩")
    before = snapshot(src)
    existing = None if absent(dst) else snapshot(dst)
    left, right = content(before), content(existing or {})
    print(f"원본 {src}\nObsidian {dst}\n보관 {saved}")
    for root, tree in ((src, before), (dst, existing)):
        if tree is not None:
            managed = content(tree)
            print(root, "동기화 제외", sorted(k for k in tree if "/" not in k and k not in managed))
    check(any(is_note(k) for k in left), "원본 책 폴더 확인 필요")
    left_error = inspect_notes(src, left)
    right_error = inspect_notes(dst, right) if existing is not None else None
    mismatch = existing is not None and left != right
    if mismatch:
        print("PDFtoMD에만", sorted(left.keys() - right.keys()))
        print("Obsidian에만", sorted(right.keys() - left.keys()))
        print("내용 또는 유형 다름", sorted(k for k in left.keys() & right.keys() if left[k] != right[k]))
        print("우선본 제한", {"pdf": left_error, "obsidian": right_error})
        if not prefer:
            check(approval is None, "우선본 선택 필요")
            print("우선본 선택 필요: --prefer pdf 또는 --prefer obsidian, 아니면 보류")
            return
    else:
        check(prefer is None, "불일치 상태 변경. 우선본 옵션 없이 다시 확인")
    use_vault = prefer == "obsidian"
    error = right_error if use_vault else left_error
    check(not error, error)
    chosen = right if use_vault else left
    mode = ("신규 복사" if existing is None else "동일 · 이동만" if not mismatch
            else "Obsidian 우선" if use_vault else "PDFtoMD 우선")
    print("처리 방식", mode)
    updated = current.copy()
    for field in remember:
        updated[field] = str({"copy": vault, "archive": archive}[field])
    print("기본값 변경 항목", sorted(remember), "실행 후 기본값", updated)
    backup_root = archive if use_vault or vault.stat().st_dev == archive.stat().st_dev else vault
    plan = [str(src), str(dst), str(saved), current, updated, sorted(remember),
            before, existing, prefer, str(backup_root)]
    key = hashlib.sha256(json.dumps(plan, sort_keys=True).encode()).hexdigest()
    backup = None
    if mismatch:
        side = "PDFtoMD" if use_vault else "Obsidian"
        prefix = f".pdftomd-backup-{side}-{key[:12]}-"
        i = 1
        while not absent(backup_root / (prefix + str(i))):
            i += 1
        backup = backup_root / (prefix + str(i)) / src.name
        print("교체 전 전체 백업 예정", backup)
    token = hashlib.sha256((key + str(backup)).encode()).hexdigest()
    if approval is None:
        print("미리보기 코드", token)
        return token
    check(approval == token, "계획 불일치. 다시 미리보기 후 승인 필요")
    expected = before
    if use_vault:
        expected = replace_tree(dst, chosen, src, before, backup)
    elif existing is None or mismatch:
        replace_tree(src, chosen, dst, existing, backup)
    check(snapshot(src) == expected and content(snapshot(dst)) == chosen, "보관 전 대조 실패")
    print("SHA-256 일치", sum(v is not None for v in chosen.values()), "파일", flush=True)
    src.rename(saved)
    check(absent(src) and snapshot(saved) == expected and content(snapshot(dst)) == chosen,
          f"이동 후 확인 필요 {saved}")
    print("보관 완료", sum(v is not None for v in expected.values()), "파일", flush=True)
    if remember:
        check(defaults() == current, "기본값이 변경되어 저장 중단")
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=CONFIG.parent, delete=False) as f:
            json.dump(updated, f, ensure_ascii=False, indent=2)
        Path(f.name).replace(CONFIG)
        print("기본값 저장 완료")


def discover():
    cfg = defaults()
    base, vault, archive = (Path(cfg[k]) for k in ("base", "copy", "archive"))
    regular(base)
    rows, held = [], []
    for book in sorted(base.iterdir(), key=lambda p: p.name.casefold()):
        if (book in (vault, archive, base / DONE) or book.name.startswith((".", "__"))
                or book.is_symlink() or book.is_junction() or not book.is_dir()):
            continue
        try:
            items = list(book.iterdir())
            if not any(is_note(p.name) for p in items):
                continue
            extra = [p.name for p in items if p.suffix.lower() == ".md" and not is_note(p.name)]
            check(not extra, f"번호 없는 Markdown 확인 {extra}")
            tree = content(inventory(book))
            notes = sorted(k for k in tree if is_note(k))
            check(notes and sorted(int(k.split("_")[0]) for k in notes)
                  == list(range(1, len(notes)+1)), "노트 번호 중복·누락")
            check(all(tree[k] for k in notes) and tree.get("assets") is None,
                  "빈 노트 또는 잘못된 구조")
            check(absent(archive / book.name), "보관 위치에 동명 폴더 존재")
            count = sum(v is not None for v in tree.values()) - len(notes)
            dst = vault / book.name
            status = "신규 복사" if "assets" in tree else "노트만 복사"
            if not absent(dst):
                regular(dst)
                check(dst.is_dir(), "복사 위치에 동명 파일 존재")
                other = content(inventory(dst))
                same = tree == other and all(
                    v is None or digest(book / k) == digest(dst / k) for k, v in tree.items())
                status = "동일 · 이동만" if same else "불일치 · 우선본 선택 필요"
            rows.append((book.name, len(notes), count, status))
        except (OSError, ValueError) as exc:
            held.append((book.name, str(exc)))
    key = hashlib.sha256(json.dumps([cfg, rows, held], sort_keys=True).encode()).hexdigest()
    return rows, held, key


def selection(rows, query, previous, current):
    check(previous == current, "목록 변경 또는 코드 불일치. 다시 조회하고 선택하세요.")
    check(rows, "선택 가능한 책 없음")
    if query.strip().lower() in ("전체", "all"):
        return [r[0] for r in rows]
    chosen = set()
    for part in query.replace("–", "-").split(","):
        match = re.fullmatch(r"\s*(\d+)(?:\s*-\s*(\d+))?\s*", part)
        check(match, "전체 또는 1,3-5 형식으로 선택")
        start, end = int(match[1]), int(match[2] or match[1])
        check(1 <= start <= end <= len(rows), "선택 번호 범위 오류")
        chosen.update(range(start, end+1))
    return [rows[i-1][0] for i in sorted(chosen)]


def show_candidates(query=None, previous=None):
    print("현재 기본값", defaults())
    rows, held, key = discover()
    if query is not None:
        for name in selection(rows, query, previous, key):
            print("선택", name)
        return
    print(f"선택 가능 {len(rows)}권 / 확인 필요 {len(held)}권")
    for i, (name, notes, assets, status) in enumerate(rows, 1):
        print(i, name, "노트", notes, "assets 파일", assets, status)
    for name, reason in held:
        print("보류", name, reason)
    if rows:
        print("목록 코드", key)



if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("book", nargs="?")
    parser.add_argument("--copy-to")
    parser.add_argument("--archive-to")
    parser.add_argument("--remember", action="append", choices=["copy", "archive"], default=[])
    parser.add_argument("--prefer", choices=["pdf", "obsidian"])
    parser.add_argument("--approved-plan")
    parser.add_argument("--select")
    parser.add_argument("--list-id")
    parser.add_argument("--defaults", action="store_true")
    args = parser.parse_args()
    if not args.book:
        if args.approved_plan or args.prefer or args.remember or args.copy_to or args.archive_to:
            parser.error("실행 옵션은 책 폴더를 지정한 경우만 사용")
        if args.defaults:
            print("현재 기본값", defaults())
        else:
            show_candidates(args.select, args.list_id)
    elif args.select or args.list_id or args.defaults:
        parser.error("목록 조회와 개별 책 처리는 별도 명령으로 실행")
    else:
        finalize(args.book, args.approved_plan, args.copy_to, args.archive_to, args.remember, args.prefer)
