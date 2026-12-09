"""Count visible text and inspect paragraph notes and embeds in pdftomd Markdown."""
import argparse
from collections import Counter
from pathlib import Path
import re
import unicodedata
from urllib.parse import unquote


SUMMARY_TITLE = "> [!summary] 이 노트의 요약"


def split_summary(text):
    """Separate the generated callout from source text and flag structural issues."""
    text = text.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    body = re.sub(r"\A---[ \t]*\n.*?\n---[ \t]*(?:\n|\Z)", "", text, flags=re.S)
    lines = body.lstrip("\n").splitlines(keepends=True)
    if not lines or lines[0].rstrip() != SUMMARY_TITLE:
        return body, ["독서용 요약 누락 또는 위치 확인"]
    end = 1
    while end < len(lines) and lines[end].startswith(">"):
        end += 1
    summary = " ".join(line[1:].strip() for line in lines[1:end]).strip()
    items = [line.rstrip() for line in lines[1:end]]
    source = "".join(lines[end:])
    issues = []
    if not 2 <= len(items) <= 4 or any(not line.startswith("> - ") or not line[4:].strip() for line in items):
        issues.append("독서용 요약은 문장마다 하이픈 목록 한 항목으로 작성")
    if any(line.rstrip() == SUMMARY_TITLE for line in lines[end:]):
        issues.append("독서용 요약 중복 확인")
    if not 2 <= len(re.findall(r"[.!?。！？]+[’”」]*(?=\s|$)", summary)) <= 4:
        issues.append("독서용 요약 2~4문장 확인")
    return source, issues


def measure_text(text):
    text, _ = split_summary(text)
    text = re.sub(r"(?:^|\n)(?:\*\*)?다음 지식 노트\s*:(?:\*\*)?[^\n]*\s*\Z", "", text)
    words, refs, defs, embeds = [], [], [], []
    fence = None
    for line in text.splitlines():
        delimiter = re.match(r"^ {0,3}(\x60{3,}|~{3,})(.*)$", line)
        if fence:
            if delimiter and delimiter[1].startswith(fence) and not delimiter[2].strip():
                fence = None
            else:
                words.append(line)
            continue
        if delimiter:
            fence = delimiter[1]
            continue
        # Preserve inline code and math symbols when stripping prose formatting.
        parts = re.split(r"(\x60+[^\x60\n]+\x60+|\$\$[^\n]+?\$\$|\$[^$\n]+\$)", line)
        for i, part in enumerate(parts):
            if i % 2:
                parts[i] = part.strip(chr(96)) if part.startswith(chr(96)) else part.strip("$")
                continue
            part = re.sub(r"^\s*(?:>\s*)+", "", part)
            part = re.sub(r"^\[![\w-]+\][+-]?\s*", "", part)
            part = re.sub(r"^\s*(?:#{1,6}\s+|[-+*]\s+|\d+[.)]\s+)", "", part)
            defn = re.match(r"^\[\^([^\]]+)\]:\s*", part)
            if defn:
                defs.append(defn[1])
                part = part[defn.end():]
            refs.extend(re.findall(r"\[\^([^\]]+)\]", part))
            part = re.sub(r"\[\^[^\]]+\]", "", part)
            def embed(match):
                dest = next(g for g in match.groups() if g is not None)
                embeds.append(unquote(dest.split("|")[0]))
                return ""
            part = re.sub(r"!\[\[([^\]]+)\]\]|!\[[^\]]*\]\((?:<([^>]+)>|((?:[^()\n]|\([^()\n]*\))+))\)", embed, part)
            part = re.sub(r"\[\[([^\]]+)\]\]", lambda m: m[1].split("|")[-1], part)
            part = re.sub(r"\[([^\]]+)\]\((?:<[^>]+>|(?:[^()\n]|\([^()\n]*\))+)\)", r"\1", part)
            part = re.sub(r"(\*{1,3}|_{2}|~~)(\S(?:.*?\S)?)\1", r"\2", part)
            parts[i] = part
        words.append("".join(parts))
    clean = " ".join(unicodedata.normalize("NFC", " ".join(words)).split())
    return len(clean), refs, defs, embeds, fence


def inspect_note(path):
    text = path.read_text("utf-8-sig")
    count, refs, defs, embeds, fence = measure_text(text)
    errors = [f"Missing definition: {x}" for x in sorted(set(refs) - set(defs))]
    errors += [f"Unreferenced definition: {x}" for x in sorted(set(defs) - set(refs))]
    errors += [f"Duplicate definition: {x}" for x, n in Counter(defs).items() if n > 1]
    errors += [f"Missing embed: {x}" for x in embeds if "://" not in x and not (path.parent / x).is_file()]
    errors.extend(split_summary(text)[1])
    if fence:
        errors.append("Unclosed code fence")
    return count, errors


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("notes", nargs="+", type=Path)
    failed = False
    for path in parser.parse_args().notes:
        count, errors = inspect_note(path)
        print(f"{path.name}\t{count}\t" + " | ".join(errors))
        failed |= bool(errors)
    raise SystemExit(int(failed))
