"""routing_rules.md를 사용자가 지정한 열람용 형식(md / xlsx / hwpx)으로 내보내는 스크립트."""
import argparse
import html
import re
import shutil
import sys
import zipfile
from pathlib import Path


def parse_md_blocks(md_text: str):
    """Markdown을 (type, data) 블록 리스트로 단순 파싱: heading, text, table."""
    lines = md_text.splitlines()
    blocks = []
    i = 0
    while i < len(lines):
        line = lines[i].rstrip()
        stripped = line.strip()
        if not stripped or stripped == "---":
            i += 1
            continue
        if stripped.startswith("#"):
            m = re.match(r"^(#+)\s+(.*)$", stripped)
            if m:
                blocks.append(("heading", (len(m.group(1)), clean_md_inline(m.group(2)))))
                i += 1
                continue
        if stripped.startswith("|") and i + 1 < len(lines) and re.match(r"^\s*\|[\s:\-|]+\|\s*$", lines[i + 1]):
            table_rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                raw_row = lines[i].strip().strip("|")
                if not re.match(r"^[\s:\-|]+$", raw_row):
                    cells = [clean_md_inline(c.strip()) for c in raw_row.split("|")]
                    table_rows.append(cells)
                i += 1
            if table_rows:
                blocks.append(("table", table_rows))
            continue
        blocks.append(("text", clean_md_inline(stripped)))
        i += 1
    return blocks


def clean_md_inline(text: str) -> str:
    text = text.replace("<br>", "\n").replace("<br/>", "\n").replace("<br />", "\n")
    text = re.sub(r"\*\*(.*?)\*\*", r"\1", text)
    text = re.sub(r"`([^`]+)`", r"\1", text)
    text = re.sub(r"^\s*>\s*", "", text)
    return text.strip()


def export_md(src: Path, dst: Path):
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src, dst)


def export_xlsx(src: Path, dst: Path):
    import openpyxl
    from openpyxl.styles import Alignment, Font, PatternFill, Border, Side

    blocks = parse_md_blocks(src.read_text(encoding="utf-8"))
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "온나라접수규칙"

    header_fill = PatternFill("solid", fgColor="D9E2F3")
    section_fill = PatternFill("solid", fgColor="F2F4F8")
    thin = Side(style="thin", color="BFBFBF")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)

    row_idx = 1
    max_col = 1
    for btype, data in blocks:
        if btype == "heading":
            lvl, text = data
            cell = ws.cell(row=row_idx, column=1, value=text)
            cell.font = Font(bold=True, size=14 if lvl == 1 else (12 if lvl == 2 else 11))
            if lvl <= 2:
                cell.fill = section_fill
            cell.alignment = Alignment(vertical="center", wrap_text=True)
            row_idx += 1
        elif btype == "text":
            cell = ws.cell(row=row_idx, column=1, value=data)
            cell.alignment = Alignment(vertical="center", wrap_text=True)
            row_idx += 1
        elif btype == "table":
            for r_i, trow in enumerate(data):
                for c_i, val in enumerate(trow, start=1):
                    cell = ws.cell(row=row_idx, column=c_i, value=val)
                    cell.border = border
                    cell.alignment = Alignment(vertical="center", wrap_text=True)
                    if r_i == 0:
                        cell.font = Font(bold=True)
                        cell.fill = header_fill
                    if c_i > max_col:
                        max_col = c_i
                row_idx += 1
            row_idx += 1  # 표 뒤 빈 줄

    for col in range(1, max_col + 1):
        col_letter = openpyxl.utils.get_column_letter(col)
        longest = 14
        for r in range(1, row_idx):
            v = ws.cell(row=r, column=col).value
            if v:
                first_line = max(str(v).splitlines(), key=len, default="")
                longest = max(longest, min(48, int(len(first_line) * 1.4) + 2))
        ws.column_dimensions[col_letter].width = longest

    dst.parent.mkdir(parents=True, exist_ok=True)
    wb.save(dst)


def export_hwpx(src: Path, dst: Path):
    """순수 stdlib으로 유효한 OWPML(.hwpx) 문서를 생성한다."""
    blocks = parse_md_blocks(src.read_text(encoding="utf-8"))

    para_xml = []
    tbl_id = 1000
    for btype, data in blocks:
        if btype == "heading":
            lvl, text = data
            pr = "1" if lvl <= 2 else "0"
            para_xml.append(
                f'<hp:p id="0" paraPrIDRef="{pr}" styleIDRef="0" pageBreak="0" columnBreak="0" merged="0">'
                f'<hp:run charPrIDRef="{1 if lvl <= 2 else 0}"><hp:t>{html.escape(text)}</hp:t></hp:run></hp:p>'
            )
        elif btype == "text":
            para_xml.append(
                f'<hp:p id="0" paraPrIDRef="0" styleIDRef="0" pageBreak="0" columnBreak="0" merged="0">'
                f'<hp:run charPrIDRef="0"><hp:t>{html.escape(data)}</hp:t></hp:run></hp:p>'
            )
        elif btype == "table":
            tbl_id += 1
            nrows = len(data)
            ncols = max(len(r) for r in data)
            col_w = int(42520 / max(1, ncols))  # A4 본문 폭 기준
            rows_xml = []
            for r_i, trow in enumerate(data):
                cells_xml = []
                padded = trow + [""] * (ncols - len(trow))
                for c_i, val in enumerate(padded):
                    lines_in_cell = val.splitlines() or [""]
                    ps = "".join(
                        f'<hp:p id="0" paraPrIDRef="0" styleIDRef="0" pageBreak="0" columnBreak="0" merged="0">'
                        f'<hp:run charPrIDRef="{1 if r_i == 0 else 0}"><hp:t>{html.escape(ln)}</hp:t></hp:run></hp:p>'
                        for ln in lines_in_cell
                    )
                    cells_xml.append(
                        f'<hp:tc name="" header="{1 if r_i == 0 else 0}" hasMargin="0" protect="0" editable="0" dirty="0" borderFillIDRef="2">'
                        f'<hp:subList id="" textDirection="HORIZONTAL" lineWrap="BREAK" vertAlign="CENTER" linkListIDRef="0" linkListNextIDRef="0" textWidth="0" textHeight="0" hasTextRef="0" hasNumRef="0">{ps}</hp:subList>'
                        f'<hp:cellAddr colAddr="{c_i}" rowAddr="{r_i}"/>'
                        f'<hp:cellSpan colSpan="1" rowSpan="1"/>'
                        f'<hp:cellSz width="{col_w}" height="1800"/>'
                        f'<hp:cellMargin left="283" right="283" top="141" bottom="141"/>'
                        f'</hp:tc>'
                    )
                rows_xml.append(f'<hp:tr>{"".join(cells_xml)}</hp:tr>')
            para_xml.append(
                f'<hp:p id="0" paraPrIDRef="0" styleIDRef="0" pageBreak="0" columnBreak="0" merged="0">'
                f'<hp:run charPrIDRef="0">'
                f'<hp:tbl id="{tbl_id}" zOrder="0" numberingType="TABLE" textWrap="TOP_AND_BOTTOM" textFlow="BOTH_SIDES" lock="0" dropcapstyle="None" pageBreak="CELL" repeatHeader="1" rowCnt="{nrows}" colCnt="{ncols}" cellSpacing="0" borderFillIDRef="2" noAdjust="0">'
                f'<hp:sz width="{col_w * ncols}" widthRelTo="ABSOLUTE" height="{1800 * nrows}" heightRelTo="ABSOLUTE" protect="0"/>'
                f'<hp:pos treatAsChar="1" affectLSpacing="0" flowWithText="1" allowOverlap="0" holdAnchorAndSO="0" vertRelTo="PARA" horzRelTo="COLUMN" vertAlign="TOP" horzAlign="LEFT" vertOffset="0" horzOffset="0"/>'
                f'<hp:outMargin left="141" right="141" top="141" bottom="141"/>'
                f'<hp:inMargin left="283" right="283" top="141" bottom="141"/>'
                f'{"".join(rows_xml)}'
                f'</hp:tbl></hp:run></hp:p>'
            )

    section_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes" ?>'
        '<hs:sec xmlns:ha="http://www.hancom.co.kr/hwpml/2011/app" '
        'xmlns:hp="http://www.hancom.co.kr/hwpml/2011/paragraph" '
        'xmlns:hs="http://www.hancom.co.kr/hwpml/2011/section" '
        'xmlns:hc="http://www.hancom.co.kr/hwpml/2011/core">'
        + "".join(para_xml)
        + "</hs:sec>"
    )

    header_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes" ?>'
        '<hh:head xmlns:hh="http://www.hancom.co.kr/hwpml/2011/head" '
        'xmlns:hc="http://www.hancom.co.kr/hwpml/2011/core" version="1.4" secCnt="1">'
        '<hh:beginNum page="1" footnote="1" endnote="1" pic="1" tbl="1" equation="1"/>'
        '<hh:refList>'
        '<hh:fontfaces itemCnt="1"><hh:fontface lang="HANGUL" fontCnt="1">'
        '<hh:font id="0" face="맑은 고딕" type="TTF" isEmbedded="0"/>'
        '</hh:fontface></hh:fontfaces>'
        '<hh:borderFills itemCnt="2">'
        '<hh:borderFill id="1" threeD="0" shadow="0" centerLine="NONE" breakCellSeparateLine="0">'
        '<hh:leftBorder type="NONE" width="0.1 mm" color="#000000"/>'
        '<hh:rightBorder type="NONE" width="0.1 mm" color="#000000"/>'
        '<hh:topBorder type="NONE" width="0.1 mm" color="#000000"/>'
        '<hh:bottomBorder type="NONE" width="0.1 mm" color="#000000"/>'
        '</hh:borderFill>'
        '<hh:borderFill id="2" threeD="0" shadow="0" centerLine="NONE" breakCellSeparateLine="0">'
        '<hh:leftBorder type="SOLID" width="0.12 mm" color="#888888"/>'
        '<hh:rightBorder type="SOLID" width="0.12 mm" color="#888888"/>'
        '<hh:topBorder type="SOLID" width="0.12 mm" color="#888888"/>'
        '<hh:bottomBorder type="SOLID" width="0.12 mm" color="#888888"/>'
        '</hh:borderFill>'
        '</hh:borderFills>'
        '<hh:charProperties itemCnt="2">'
        '<hh:charPr id="0" height="1000" textColor="#000000" shadeColor="none" useFontSpace="0" useKerning="0" symMark="NONE" borderFillIDRef="1">'
        '<hh:fontRef hangul="0" latin="0" hanja="0" japanese="0" other="0" symbol="0" user="0"/>'
        '</hh:charPr>'
        '<hh:charPr id="1" height="1100" textColor="#000000" shadeColor="none" useFontSpace="0" useKerning="0" symMark="NONE" borderFillIDRef="1">'
        '<hh:fontRef hangul="0" latin="0" hanja="0" japanese="0" other="0" symbol="0" user="0"/>'
        '<hh:bold/>'
        '</hh:charPr>'
        '</hh:charProperties>'
        '<hh:paraProperties itemCnt="2">'
        '<hh:paraPr id="0" tabPrIDRef="0" condense="0" fontLineHeight="0" snapToGrid="1" suppressLineNumbers="0" checked="0">'
        '<hh:align horizontal="LEFT" vertical="BASELINE"/>'
        '<hh:lineSpacing type="PERCENT" value="140" unit="HWPUNIT"/>'
        '</hh:paraPr>'
        '<hh:paraPr id="1" tabPrIDRef="0" condense="0" fontLineHeight="0" snapToGrid="1" suppressLineNumbers="0" checked="0">'
        '<hh:align horizontal="LEFT" vertical="BASELINE"/>'
        '<hh:margin><hc:prev value="400" unit="HWPUNIT"/><hc:next value="150" unit="HWPUNIT"/></hh:margin>'
        '<hh:lineSpacing type="PERCENT" value="140" unit="HWPUNIT"/>'
        '</hh:paraPr>'
        '</hh:paraProperties>'
        '</hh:refList>'
        '</hh:head>'
    )

    content_hpf = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes" ?>'
        '<opf:package xmlns:opf="http://www.idpf.org/2007/opf/" version="" unique-identifier="" id="">'
        '<opf:metadata><opf:title>온나라 접수 배정 규칙</opf:title><opf:language>ko</opf:language></opf:metadata>'
        '<opf:manifest>'
        '<opf:item id="header" href="Contents/header.xml" media-type="application/xml"/>'
        '<opf:item id="section0" href="Contents/section0.xml" media-type="application/xml"/>'
        '</opf:manifest>'
        '<opf:spine><opf:itemref idref="header" linear="yes"/><opf:itemref idref="section0" linear="yes"/></opf:spine>'
        '</opf:package>'
    )

    container_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes" ?>'
        '<ocf:container xmlns:ocf="urn:oasis:names:tc:opendocument:xmlns:container">'
        '<ocf:rootfiles>'
        '<ocf:rootfile full-path="Contents/content.hpf" media-type="application/hwpml-package+xml"/>'
        '</ocf:rootfiles></ocf:container>'
    )

    version_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes" ?>'
        '<hv:HCFVersion xmlns:hv="http://www.hancom.co.kr/hwpml/2011/version" '
        'tagetApplication="WORDPROCESSOR" major="5" minor="0" micro="5" buildNumber="0" os="1" xmlVersion="1.4" application="Hancom Office Hangul"/>'
    )

    dst.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(dst, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("mimetype", "application/hwp+zip", compress_type=zipfile.ZIP_STORED)
        zf.writestr("version.xml", version_xml.encode("utf-8"))
        zf.writestr("META-INF/container.xml", container_xml.encode("utf-8"))
        zf.writestr("Contents/content.hpf", content_hpf.encode("utf-8"))
        zf.writestr("Contents/header.xml", header_xml.encode("utf-8"))
        zf.writestr("Contents/section0.xml", section_xml.encode("utf-8"))


def main():
    parser = argparse.ArgumentParser(description="routing_rules.md 열람용 파일 내보내기")
    parser.add_argument("input_md", help="원본 routing_rules.md 경로")
    parser.add_argument("output_path", help="저장할 열람용 파일 경로")
    parser.add_argument("--format", choices=["md", "xlsx", "hwpx"], default=None)
    args = parser.parse_args()

    src = Path(args.input_md)
    dst = Path(args.output_path)
    if not src.exists():
        print(f"ERROR: Source file not found: {src}")
        sys.exit(1)

    fmt = args.format or dst.suffix.lstrip(".").lower()
    if fmt == "md":
        export_md(src, dst)
    elif fmt == "xlsx":
        export_xlsx(src, dst)
    elif fmt == "hwpx":
        export_hwpx(src, dst)
    else:
        print(f"ERROR: Unsupported format: {fmt} (choose md, xlsx, or hwpx)")
        sys.exit(1)

    print(f"OK: exported ({fmt}) -> {dst} ({dst.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
