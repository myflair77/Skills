"""Read PDFtoMD metadata, apply reviewed changes and render audit reports."""
import argparse
import runpy
from collections import defaultdict
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import tempfile

import yaml


RULES = Path(__file__).resolve().parents[2] / "pdftomd/references/conversion-guidelines.md"
NUMBERED = re.compile(r"^\d{3,}[_ ].+\.md$", re.I)
HEADER = re.compile(r"\A---[ \t]*\r?\n(.*?)^---[ \t]*(?:\r?\n|\Z)", re.M | re.S)
SKIP = {"pdftomd", "첨부 파일", "attachments", "assets", "backup", "backups",
        "백업", "tmp", "temp", "staging", "__pycache__"}
BOM = b"\xef\xbb\xbf"


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def schema(path):
    doc = path.read_text("utf-8-sig").split("## 7.", 1)[1].split("\n## 8.", 1)[0]
    example = re.search(r"^\x60{3}yaml\n---\n(.*?)\n---\n\x60{3}", doc, re.M | re.S)
    types_table = doc.split("### 노트유형", 1)[1].split("\n### ", 1)[0]
    types = re.findall(r"^\| ([^|\n]+?) \|", types_table, re.M)[1:]
    if not example or not types:
        raise ValueError("pdftomd 제7절의 예시와 유형 표를 확인하세요.")
    return yaml.safe_load(example[1]), types


def valid(key, value, fields, types):
    if key == "노트유형":
        return value == "" or value in types
    template = fields[key]
    if type(template) is int and value is None:
        return True
    if type(value) is not type(template):
        return False
    return not isinstance(value, list) or all(type(v) is str for v in value)


def parse(raw):
    text = raw.decode("utf-8-sig")
    head = HEADER.match(text)
    if not head:
        if re.match(r"\A\s*---[ \t]*(?:\r?\n|\Z)", text):
            raise ValueError("손상된 YAML 경계")
        return text, None, {}, []
    tree = yaml.compose(head[1], Loader=yaml.SafeLoader)
    if tree is not None and not isinstance(tree, yaml.MappingNode):
        raise ValueError("YAML 속성은 매핑이어야 함")
    pairs = tree.value if tree else []
    keys = [k.value for k, _ in pairs]
    if not all(isinstance(k, str) for k in keys) or len(set(keys)) != len(keys):
        raise ValueError("복합 키 또는 중복 키")
    return text, head, yaml.safe_load(head[1]) or {}, pairs


def skipped(name):
    return name.startswith(".") or name.casefold() in SKIP or bool(
        re.search(r"(?:^|[ _.-])(?:backup|백업|staging)(?:$|[ _.-])", name, re.I))


def redirected(path):
    return path.is_symlink() or bool(getattr(path.lstat(), "st_file_attributes", 0)
                                     & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 1024))


def inside(book, path):
    return path.resolve().is_relative_to(book) and all(
        not redirected(p) for p in [path, *path.parents] if p.is_relative_to(book) and p.exists())


def scan_book(folder, names, fields, types, measure_text, split_summary):
    warnings, notes, records = [], [], {}
    record = folder / ".pdftomd/work.json"
    if record.is_file() and inside(folder, record):
        try:
            data = json.loads(record.read_text("utf-8-sig"))
            for entry in data["notes"]:
                path = folder / entry["file"]
                if not inside(folder, path) or path.suffix.lower() != ".md" or any(
                    skipped(part) for part in path.resolve().relative_to(folder).parts[:-1]
                ):
                    warnings.append(f"기록 경로 범위 확인: {path}")
                else:
                    records[path.resolve()] = entry
        except (OSError, KeyError, ValueError, TypeError) as exc:
            warnings.append(f"작업 기록 확인: {exc}")
    candidates = set(records)
    for name in names:
        if NUMBERED.match(name):
            path = folder / name
            if inside(folder, path):
                candidates.add(path)
    for p in sorted(candidates):
        try:
            raw = p.read_bytes()
            if p not in records and "《" not in p.name and "다음 지식 노트" not in raw.decode("utf-8-sig"):
                continue
            _, _, meta, _ = parse(raw)
            values = {k: meta[k] for k in fields if k in meta}
            issues = [f"{k} 누락" for k in fields if k not in meta]
            issues += [f"{k} 값/형식 확인" for k in values if not valid(k, values[k], fields, types)]
            text = raw.decode("utf-8-sig")
            issues.extend(split_summary(text)[1])
            chars = measure_text(text)[0]
            target = max(1, (chars + 500) // 1000)
            margin = max(1, (target + 2) // 4)
            band = [max(1, target - margin), target + margin]
            if chars < 4000 and meta.get("노트유형") in ("서문", "안내", "맺음말"):
                band = None
            tags = values.get("tags")
            if "tags" in meta and next(reversed(meta)) != "tags":
                issues.append("tags 위치: YAML 마지막으로 이동")
            if band and isinstance(tags, list) and not band[0] <= len(tags) <= band[1]:
                issues.append(f"태그 내용 검토 후보: {chars}자, {len(tags)}개, 참고 {band[0]}~{band[1]}개")
            if isinstance(tags, list) and len({str(v) for v in tags}) != len(tags):
                issues.append("태그 중복")
            exc = records.get(p, {}).get("type_exception") or {}
            exception = None
            if meta.get("노트유형") == "":
                if isinstance(exc, dict) and all(isinstance(exc.get(k), str) and exc[k].strip()
                                                for k in ("source_heading", "reason")):
                    exception = {k: exc[k] for k in ("source_heading", "reason")}
                else:
                    issues.append("빈 유형의 원문 명칭·예외 이유 확인")
            if record.is_file() and p not in records:
                issues.append("작업 기록에 없는 실제 노트")
            notes.append(dict(file=str(p.relative_to(folder)), sha256=digest(raw),
                              body_chars=chars, tag_band=band, values=values, issues=issues, exception=exception))
        except (OSError, ValueError, yaml.YAMLError, TypeError) as exc:
            warnings.append(f"{p.name}: {exc}")
    if not (notes or warnings or record.is_file()):
        return None
    return dict(folder=str(folder), notes=notes, warnings=warnings,
                recorded=[str(p) for p in records])


def finish_books(books):
    # A recorded note can live in a nested folder that also looks like a legacy book.
    owners = {}
    for book in books:
        for path in book.pop("recorded"):
            previous = owners.setdefault(path, book["folder"])
            if previous != book["folder"]:
                book["warnings"].append(f"다른 도서 기록에도 포함: {path} ({previous})")
    for book in books:
        book["notes"] = [n for n in book["notes"] if owners.get(
            str(Path(book["folder"]) / n["file"]), book["folder"]) == book["folder"]]
    return [book for book in books if book["notes"] or book["warnings"]
            or (Path(book["folder"]) / ".pdftomd/work.json").is_file()]


def compare_edition(book, fields):
    for key in sorted(fields.keys() - {"tags", "노트유형"}):
        groups = {json.dumps(n["values"][key], ensure_ascii=False, default=str)
                  for n in book["notes"] if key in n["values"]}
        if len(groups) > 1:
            book["warnings"].append(f"{key} 노트 간 값 불일치: " + ", ".join(sorted(groups)))


def scan(roots, rules):
    fields, types = schema(rules)
    counter = RULES.parents[1] / "scripts/note_check.py"
    if not counter.is_file():
        counter = rules.resolve().parents[1] / "scripts/note_check.py"
    helpers = runpy.run_path(str(counter))
    measure_text, split_summary = helpers["measure_text"], helpers["split_summary"]
    books, warnings, visited = [], [], set()
    for root in roots:
        root = root.resolve()
        if not root.is_dir():
            warnings.append(f"폴더 경로 확인 필요: {root}")
            continue
        for here, dirs, files in os.walk(root, onerror=lambda e: warnings.append(str(e))):
            folder = Path(here)
            if folder in visited:
                dirs.clear()
                continue
            visited.add(folder)
            has_record_folder = ".pdftomd" in dirs
            dirs[:] = sorted(d for d in dirs if not skipped(d) and not redirected(folder / d))
            if has_record_folder or any(NUMBERED.match(n) for n in files):
                book = scan_book(folder, files, fields, types, measure_text, split_summary)
                if book:
                    books.append(book)
    books = finish_books(books)
    for book in books:
        compare_edition(book, fields)
    return dict(rules=str(rules.resolve()), rules_sha256=digest(rules.read_bytes()),
                books=books, warnings=warnings)


def replace_fields(raw, changes):
    text, head, meta, pairs = parse(raw)
    move_tags = "tags" in changes and "tags" in meta and next(reversed(meta)) != "tags"
    if not move_tags and all(k in meta and type(meta[k]) is type(v) and meta[k] == v for k,v in changes.items()):
        return raw
    newline = "\r\n" if "\r\n" in text else "\n"
    header = head[1] if head else ""
    body = text[head.end():] if head else text
    if any(isinstance(t, (yaml.tokens.AnchorToken, yaml.tokens.AliasToken,
                          yaml.tokens.TagToken)) for t in yaml.scan(header)):
        raise ValueError("앵커·별칭·사용자 태그 YAML은 직접 검토")
    edits = []
    for k, node in pairs:
        if k.value not in changes or meta[k.value] == changes[k.value] and type(meta[k.value]) is type(changes[k.value]):
            continue
        start, end = node.start_mark.index, node.end_mark.index
        old = header[start:end]
        if "#" in old or k.start_mark.column or "\n" in header[k.start_mark.index:start]:
            # Block list on following lines is common. Replace only if the gap
            # contains the key separator and whitespace, with no comments.
            gap = header[k.end_mark.index:start]
            if "#" in old or k.start_mark.column or not re.fullmatch(r":\s*", gap):
                raise ValueError(f"주석·복합 YAML 값 직접 검토: {k.value}")
        value = json.dumps(changes[k.value], ensure_ascii=False)
        # An indentless YAML block sequence is valid, but its flow replacement
        # must be indented beneath the key when it starts on a new line.
        if isinstance(node, yaml.nodes.SequenceNode) and not node.flow_style and node.start_mark.column == 0:
            value = "  " + value
        tail = old[len(old.rstrip()):]
        if not old and start and header[start-1] == ":":
            value = " " + value
        edits.append((start, end, value + tail))
    for start, end, value in sorted(edits, reverse=True):
        header = header[:start] + value + header[end:]
    for key in changes.keys() - meta.keys():
        header += key + ": " + json.dumps(changes[key], ensure_ascii=False) + newline
    # Keep the tags entry after existing custom keys and newly approved fields.
    tree = yaml.compose(header, Loader=yaml.SafeLoader)
    keys = [k for k, _ in tree.value]
    for idx, key in enumerate(keys[:-1]):
        if key.value == "tags":
            if tree.flow_style or any(k.start_mark.column for k in keys):
                raise ValueError("복합 YAML 순서는 직접 검토")
            start = key.start_mark.index
            end = keys[idx + 1].start_mark.index
            block = header[start:end]
            if any(line.lstrip().startswith("#") for line in block.splitlines()):
                raise ValueError("태그 주변 주석의 소속 직접 검토")
            header = header[:start] + header[end:] + block
            break
    result = (BOM if raw.startswith(BOM) else b"") + (
        "---" + newline + header + "---" + newline + body).encode("utf-8")
    after, h, parsed, _ = parse(result)
    if parsed != {**meta, **changes} or after[h.end():] != body:
        raise ValueError("수정 후 속성·본문 대조 실패")
    return result


def apply_plan(snapshot, plan, rules):
    fields, types = schema(rules)
    if snapshot["rules_sha256"] != digest(rules.read_bytes()):
        raise ValueError("스캔 후 pdftomd 기준 변경")
    index = {(b["folder"], n["file"]): n for b in snapshot["books"] for n in b["notes"]}
    results = []
    for patch in plan:
        item = dict(folder=patch["folder"], file=patch["file"])
        try:
            row = index[(item["folder"], item["file"])]
            book = Path(item["folder"]).resolve()
            path = book / item["file"]
            if not inside(book, path) or path.suffix.lower() != ".md":
                raise ValueError("범위 밖 파일")
            values = patch["set"]
            if not values or not patch["evidence"].strip() or not all(
                k in fields and valid(k,v,fields,types) for k,v in values.items()
            ):
                raise ValueError("속성명·값·근거 확인")
            raw = path.read_bytes()
            if digest(raw) != row["sha256"]:
                raise ValueError("스캔 후 파일 변경")
            updated = replace_fields(raw, values)
            if updated != raw:
                with tempfile.NamedTemporaryFile(dir=path.parent,
                                                 delete=False) as f:
                    tmp = Path(f.name)
                    f.write(updated)
                try:
                    os.chmod(tmp, stat.S_IMODE(path.stat().st_mode))
                    if path.read_bytes() != raw:
                        raise ValueError("쓰기 직전 파일 변경")
                    os.replace(tmp, path)
                finally:
                    tmp.unlink(missing_ok=True)
            item.update(status="적용" if updated != raw else "동일", before=row["sha256"],
                        after=digest(path.read_bytes()), fields=list(values), evidence=patch["evidence"])
        except (KeyError, ValueError, TypeError, OSError, yaml.YAMLError) as exc:
            item.update(status="보류", reason=str(exc))
        results.append(item)
    return results


def link(path):
    return Path(path).resolve().as_uri()


def reports(data, summary, applied):
    lines = ["# 속성 일괄 점검 결과", "", f"점검 도서 {len(data['books'])}권", ""]
    exceptions = defaultdict(list)
    for book in data["books"]:
        directory = Path(book["folder"])
        notes = book["notes"]
        out = directory / "pdftomd/속성 점검 결과.md"
        if not inside(directory, out):
            raise ValueError(f"보고서 경로 확인: {out}")
        out.parent.mkdir(exist_ok=True)
        detail = ["# 속성 점검 결과", "", f"도서 폴더: {directory.name}", "",
                  f"점검 노트 {len(notes)}개 · 기준 SHA-256 {data['rules_sha256']}", "",
                  "## 속성 검사", "", *("- " + w for w in book["warnings"])]
        for n in notes:
            if n["issues"] or n["exception"]:
                detail += ["", f"- [{n['file']}]({link(directory/n['file'])}) " + ", ".join(n["issues"])]
            if n["exception"]:
                e = n["exception"]
                detail.append(f"  - 기록된 예외: {e['source_heading']} — {e['reason']}")
                exceptions[(e["source_heading"],e["reason"])].append((directory,n["file"]))
        detail += ["", "## 근거 확인과 조치", ""]
        actions = [a for a in applied if a["folder"] == str(directory)]
        for action in actions:
            detail.append(f"- {action['status']} · {action['file']} · {action.get('reason') or action.get('evidence', '')}")
            if "fields" in action:
                detail.append(f"  - {', '.join(action['fields'])} · {action['before']} → {action['after']}")
        if not actions:
            detail.append("이번 보고서에 연결된 적용 내역 없음.")
        out = save_report(out, detail)
        print(out)
        lines.append(f"- [{directory.name}]({link(out)}) · 점검 {len(notes)}개 · 적용 "
                     f"{sum(a['status'] == '적용' for a in actions)}개 · 보류 "
                     f"{sum(a['status'] == '보류' for a in actions)}개")
    lines += ["", "## 스킬 개선 제안", ""]
    for (heading, reason), group in exceptions.items():
        lines.append(f"- {heading} — {reason} · 도서 {len({d for d,_ in group})}권, 노트 {len(group)}개")
    if not exceptions:
        lines.append("작업 기록에서 집계된 분류 예외 없음.")
    lines += ["", *("- " + w for w in data["warnings"])]
    if summary:
        print(save_report(summary, lines))


def save_report(path, lines):
    path.parent.mkdir(parents=True,exist_ok=True)
    candidate = path
    revision = 1
    while True:
        try:
            with candidate.open("x", encoding="utf-8") as f:
                f.write("\n".join(lines) + "\n")
            return candidate
        except FileExistsError:
            revision += 1
            candidate = path.with_name(f"{path.stem} ({revision}){path.suffix}")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    cmds = ap.add_subparsers(dest="command", required=True)
    sc = cmds.add_parser("scan")
    sc.add_argument("folders", type=Path, nargs="+")
    sc.add_argument("--out", required=True, type=Path)
    ac = cmds.add_parser("apply")
    ac.add_argument("snapshot", type=Path)
    ac.add_argument("plan", type=Path)
    ac.add_argument("--out", required=True, type=Path)
    for parser in (sc, ac):
        parser.add_argument("--rules", type=Path, default=RULES)
    rp = cmds.add_parser("reports")
    rp.add_argument("snapshot", type=Path)
    rp.add_argument("--summary", type=Path)
    rp.add_argument("--applied", type=Path)
    args = ap.parse_args()
    def read(p):
        return json.loads(p.read_text("utf-8-sig"))
    if args.command == "reports":
        reports(read(args.snapshot), args.summary, read(args.applied) if args.applied else [])
        return
    if args.out.exists():
        ap.error("새 출력 파일 경로를 지정하세요.")
    if args.command == "scan":
        data = scan(args.folders, args.rules)
    else:
        data = apply_plan(read(args.snapshot), read(args.plan), args.rules)
    with args.out.open("x", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2, default=str)


if __name__ == "__main__":
    main()
