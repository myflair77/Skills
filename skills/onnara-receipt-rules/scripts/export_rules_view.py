"""routing_rules.md를 사용자가 지정한 열람용 형식(md / xlsx / hwpx)으로 내보내는 스크립트.

- `{YYMMDD}` 치환 지원 (예: `온나라_접수규칙({YYMMDD}).hwpx` -> `온나라_접수규칙(261231).hwpx`)
- 기본값으로 기존 파일을 덮어쓰지 않고 동일 날짜 파일이 있으면 `_2`, `_3` ... 으로 새로 생성
- HWPX는 한컴 한글 호환 필수 OWPML 구조(secPr, colPr, 7언어 fontfaces, tab/numbering/style,
  compatibleDocument, settings.xml, manifest.xml, container.rdf, PrvText.txt)를 모두 포함
"""
import argparse
import datetime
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


def resolve_non_overwriting_path(output_path: str, overwrite: bool = False) -> Path:
    today = datetime.date.today().strftime("%y%m%d")
    resolved = output_path.replace("{YYMMDD}", today)
    p = Path(resolved)
    if overwrite or not p.exists():
        return p
    stem = p.stem
    suffix = p.suffix
    idx = 2
    while True:
        cand = p.with_name(f"{stem}_{idx}{suffix}")
        if not cand.exists():
            return cand
        idx += 1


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
            row_idx += 1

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
    """한컴 한글 호환 완전한 OWPML(.hwpx) 문서를 생성한다."""
    md_text = src.read_text(encoding="utf-8")
    blocks = parse_md_blocks(md_text)

    # 첫 문단에 반드시 secPr + colPr를 포함해야 한컴 한글이 본문을 정상 표시함
    sec_pr = (
        '<hp:secPr id="" textDirection="HORIZONTAL" spaceColumns="1134" tabStop="8000" '
        'tabStopVal="4000" tabStopUnit="HWPUNIT" outlineShapeIDRef="1" memoShapeIDRef="0" '
        'textVerticalWidthHead="0" masterPageCnt="0">'
        '<hp:grid lineGrid="0" charGrid="0" wonggojiFormat="0"/>'
        '<hp:startNum pageStartsOn="BOTH" page="0" pic="0" tbl="0" equation="0"/>'
        '<hp:visibility hideFirstHeader="0" hideFirstFooter="0" hideFirstMasterPage="0" '
        'border="SHOW_ALL" fill="SHOW_ALL" hideFirstPageNum="0" hideFirstEmptyLine="0" showLineNumber="0"/>'
        '<hp:lineNumberShape restartType="0" countBy="0" distance="0" startNumber="0"/>'
        '<hp:pagePr landscape="WIDELY" width="59528" height="84188" gutterType="LEFT_ONLY">'
        '<hp:margin header="4252" footer="4252" gutter="0" left="5669" right="5669" top="5669" bottom="4252"/>'
        '</hp:pagePr>'
        '<hp:footNotePr>'
        '<hp:autoNumFormat type="DIGIT" userChar="" prefixChar="" suffixChar=")" supscript="0"/>'
        '<hp:noteLine length="-1" type="SOLID" width="0.12 mm" color="#000000"/>'
        '<hp:noteSpacing betweenNotes="284" belowLine="568" aboveLine="852"/>'
        '<hp:numbering type="CONTINUOUS" newNum="1"/>'
        '<hp:placement place="EACH_COLUMN" beneathText="0"/>'
        '</hp:footNotePr>'
        '<hp:endNotePr>'
        '<hp:autoNumFormat type="DIGIT" userChar="" prefixChar="" suffixChar=")" supscript="0"/>'
        '<hp:noteLine length="14692344" type="SOLID" width="0.12 mm" color="#000000"/>'
        '<hp:noteSpacing betweenNotes="0" belowLine="568" aboveLine="852"/>'
        '<hp:numbering type="CONTINUOUS" newNum="1"/>'
        '<hp:placement place="END_OF_DOCUMENT" beneathText="0"/>'
        '</hp:endNotePr>'
        '<hp:pageBorderFill type="BOTH" borderFillIDRef="1" textBorder="PAPER" headerInside="0" footerInside="0" fillArea="PAPER">'
        '<hp:offset left="1417" right="1417" top="1417" bottom="1417"/>'
        '</hp:pageBorderFill>'
        '<hp:pageBorderFill type="EVEN" borderFillIDRef="1" textBorder="PAPER" headerInside="0" footerInside="0" fillArea="PAPER">'
        '<hp:offset left="1417" right="1417" top="1417" bottom="1417"/>'
        '</hp:pageBorderFill>'
        '<hp:pageBorderFill type="ODD" borderFillIDRef="1" textBorder="PAPER" headerInside="0" footerInside="0" fillArea="PAPER">'
        '<hp:offset left="1417" right="1417" top="1417" bottom="1417"/>'
        '</hp:pageBorderFill>'
        '</hp:secPr>'
        '<hp:ctrl><hp:colPr id="" type="NEWSPAPER" layout="LEFT" colCount="1" sameSz="1" sameGap="0"/></hp:ctrl>'
    )

    para_xml = []
    preview_lines = []
    tbl_id = 1000
    first_para = True

    def wrap_para(inner_runs: str, para_pr: str = "0"):
        nonlocal first_para
        if first_para:
            first_para = False
            return (
                f'<hp:p id="0" paraPrIDRef="{para_pr}" styleIDRef="0" pageBreak="0" columnBreak="0" merged="0">'
                f'<hp:run charPrIDRef="0">{sec_pr}</hp:run>'
                f'{inner_runs}</hp:p>'
            )
        return (
            f'<hp:p id="0" paraPrIDRef="{para_pr}" styleIDRef="0" pageBreak="0" columnBreak="0" merged="0">'
            f'{inner_runs}</hp:p>'
        )

    for btype, data in blocks:
        if btype == "heading":
            lvl, text = data
            char_pr = "2" if lvl == 1 else "1"
            para_pr = "1" if lvl <= 2 else "0"
            para_xml.append(wrap_para(f'<hp:run charPrIDRef="{char_pr}"><hp:t>{html.escape(text)}</hp:t></hp:run>', para_pr))
            preview_lines.append(text)
        elif btype == "text":
            para_xml.append(wrap_para(f'<hp:run charPrIDRef="0"><hp:t>{html.escape(data)}</hp:t></hp:run>', "0"))
            preview_lines.append(data)
        elif btype == "table":
            tbl_id += 1
            nrows = len(data)
            ncols = max(len(r) for r in data)
            col_w = int(48190 / max(1, ncols))  # A4(59528) - 좌우여백(5669*2)
            rows_xml = []
            for r_i, trow in enumerate(data):
                cells_xml = []
                padded = trow + [""] * (ncols - len(trow))
                bf_id = "3" if r_i == 0 else "2"
                c_pr = "1" if r_i == 0 else "0"
                for c_i, val in enumerate(padded):
                    lines_in_cell = val.splitlines() or [""]
                    ps = "".join(
                        f'<hp:p id="0" paraPrIDRef="0" styleIDRef="0" pageBreak="0" columnBreak="0" merged="0">'
                        f'<hp:run charPrIDRef="{c_pr}"><hp:t>{html.escape(ln)}</hp:t></hp:run></hp:p>'
                        for ln in lines_in_cell
                    )
                    cells_xml.append(
                        f'<hp:tc name="" header="{1 if r_i == 0 else 0}" hasMargin="0" protect="0" editable="0" dirty="0" borderFillIDRef="{bf_id}">'
                        f'<hp:subList id="" textDirection="HORIZONTAL" lineWrap="BREAK" vertAlign="CENTER" linkListIDRef="0" linkListNextIDRef="0" textWidth="0" textHeight="0" hasTextRef="0" hasNumRef="0">{ps}</hp:subList>'
                        f'<hp:cellAddr colAddr="{c_i}" rowAddr="{r_i}"/>'
                        f'<hp:cellSpan colSpan="1" rowSpan="1"/>'
                        f'<hp:cellSz width="{col_w}" height="1800"/>'
                        f'<hp:cellMargin left="283" right="283" top="141" bottom="141"/>'
                        f'</hp:tc>'
                    )
                rows_xml.append(f'<hp:tr>{"".join(cells_xml)}</hp:tr>')
                preview_lines.append(" | ".join(padded))
            tbl_xml = (
                f'<hp:run charPrIDRef="0">'
                f'<hp:tbl id="{tbl_id}" zOrder="0" numberingType="TABLE" textWrap="TOP_AND_BOTTOM" textFlow="BOTH_SIDES" '
                f'lock="0" dropcapstyle="None" pageBreak="CELL" repeatHeader="1" rowCnt="{nrows}" colCnt="{ncols}" '
                f'cellSpacing="0" borderFillIDRef="2" noAdjust="0">'
                f'<hp:sz width="{col_w * ncols}" widthRelTo="ABSOLUTE" height="{1800 * nrows}" heightRelTo="ABSOLUTE" protect="0"/>'
                f'<hp:pos treatAsChar="1" affectLSpacing="0" flowWithText="1" allowOverlap="0" holdAnchorAndSO="0" '
                f'vertRelTo="PARA" horzRelTo="COLUMN" vertAlign="TOP" horzAlign="LEFT" vertOffset="0" horzOffset="0"/>'
                f'<hp:outMargin left="0" right="0" top="141" bottom="141"/>'
                f'<hp:inMargin left="283" right="283" top="141" bottom="141"/>'
                f'{"".join(rows_xml)}'
                f'</hp:tbl></hp:run>'
            )
            para_xml.append(wrap_para(tbl_xml, "0"))

    if first_para:
        para_xml.append(wrap_para('<hp:run charPrIDRef="0"><hp:t></hp:t></hp:run>', "0"))

    ns_decls = (
        'xmlns:ha="http://www.hancom.co.kr/hwpml/2011/app" '
        'xmlns:hp="http://www.hancom.co.kr/hwpml/2011/paragraph" '
        'xmlns:hp10="http://www.hancom.co.kr/hwpml/2016/paragraph" '
        'xmlns:hs="http://www.hancom.co.kr/hwpml/2011/section" '
        'xmlns:hc="http://www.hancom.co.kr/hwpml/2011/core" '
        'xmlns:hh="http://www.hancom.co.kr/hwpml/2011/head" '
        'xmlns:hhs="http://www.hancom.co.kr/hwpml/2011/history" '
        'xmlns:hm="http://www.hancom.co.kr/hwpml/2011/master-page" '
        'xmlns:hpf="http://www.hancom.co.kr/schema/2011/hpf" '
        'xmlns:dc="http://purl.org/dc/elements/1.1/" '
        'xmlns:opf="http://www.idpf.org/2007/opf/" '
        'xmlns:ooxmlchart="http://www.hancom.co.kr/hwpml/2016/ooxmlchart" '
        'xmlns:hwpunitchar="http://www.hancom.co.kr/hwpml/2016/HwpUnitChar" '
        'xmlns:epub="http://www.idpf.org/2007/ops" '
        'xmlns:config="urn:oasis:names:tc:opendocument:xmlns:config:1.0"'
    )
    section_xml = f'<?xml version="1.0" encoding="UTF-8" standalone="yes" ?><hs:sec {ns_decls}>{"".join(para_xml)}</hs:sec>'

    langs = ["HANGUL", "LATIN", "HANJA", "JAPANESE", "OTHER", "SYMBOL", "USER"]
    fontfaces_xml = "".join(
        f'<hh:fontface lang="{lg}" fontCnt="1">'
        f'<hh:font id="0" face="맑은 고딕" type="TTF" isEmbedded="0">'
        f'<hh:typeInfo familyType="FCAT_GOTHIC" weight="6" proportion="4" contrast="0" strokeVariation="1" armStyle="1" letterform="1" midline="1" xHeight="1"/>'
        f'</hh:font></hh:fontface>'
        for lg in langs
    )

    header_xml = (
        f'<?xml version="1.0" encoding="UTF-8" standalone="yes" ?>'
        f'<hh:head {ns_decls} version="1.4" secCnt="1">'
        f'<hh:beginNum page="1" footnote="1" endnote="1" pic="1" tbl="1" equation="1"/>'
        f'<hh:refList>'
        f'<hh:fontfaces itemCnt="7">{fontfaces_xml}</hh:fontfaces>'
        f'<hh:borderFills itemCnt="3">'
        f'<hh:borderFill id="1" threeD="0" shadow="0" centerLine="NONE" breakCellSeparateLine="0">'
        f'<hh:slash type="NONE" Crooked="0" isCounter="0"/><hh:backSlash type="NONE" Crooked="0" isCounter="0"/>'
        f'<hh:leftBorder type="NONE" width="0.1 mm" color="#000000"/><hh:rightBorder type="NONE" width="0.1 mm" color="#000000"/>'
        f'<hh:topBorder type="NONE" width="0.1 mm" color="#000000"/><hh:bottomBorder type="NONE" width="0.1 mm" color="#000000"/>'
        f'<hh:diagonal type="SOLID" width="0.1 mm" color="#000000"/>'
        f'</hh:borderFill>'
        f'<hh:borderFill id="2" threeD="0" shadow="0" centerLine="NONE" breakCellSeparateLine="0">'
        f'<hh:slash type="NONE" Crooked="0" isCounter="0"/><hh:backSlash type="NONE" Crooked="0" isCounter="0"/>'
        f'<hh:leftBorder type="SOLID" width="0.12 mm" color="#888888"/><hh:rightBorder type="SOLID" width="0.12 mm" color="#888888"/>'
        f'<hh:topBorder type="SOLID" width="0.12 mm" color="#888888"/><hh:bottomBorder type="SOLID" width="0.12 mm" color="#888888"/>'
        f'<hh:diagonal type="SOLID" width="0.1 mm" color="#000000"/>'
        f'</hh:borderFill>'
        f'<hh:borderFill id="3" threeD="0" shadow="0" centerLine="NONE" breakCellSeparateLine="0">'
        f'<hh:slash type="NONE" Crooked="0" isCounter="0"/><hh:backSlash type="NONE" Crooked="0" isCounter="0"/>'
        f'<hh:leftBorder type="SOLID" width="0.12 mm" color="#888888"/><hh:rightBorder type="SOLID" width="0.12 mm" color="#888888"/>'
        f'<hh:topBorder type="SOLID" width="0.12 mm" color="#888888"/><hh:bottomBorder type="SOLID" width="0.12 mm" color="#888888"/>'
        f'<hh:diagonal type="SOLID" width="0.1 mm" color="#000000"/>'
        f'<hc:fillBrush><hc:winBrush faceColor="#D9E2F3" hatchColor="#999999" alpha="0"/></hc:fillBrush>'
        f'</hh:borderFill>'
        f'</hh:borderFills>'
        f'<hh:charProperties itemCnt="3">'
        f'<hh:charPr id="0" height="900" textColor="#000000" shadeColor="none" useFontSpace="0" useKerning="0" symMark="NONE" borderFillIDRef="1">'
        f'<hh:fontRef hangul="0" latin="0" hanja="0" japanese="0" other="0" symbol="0" user="0"/>'
        f'<hh:ratio hangul="100" latin="100" hanja="100" japanese="100" other="100" symbol="100" user="100"/>'
        f'<hh:spacing hangul="0" latin="0" hanja="0" japanese="0" other="0" symbol="0" user="0"/>'
        f'<hh:relSz hangul="100" latin="100" hanja="100" japanese="100" other="100" symbol="100" user="100"/>'
        f'<hh:offset hangul="0" latin="0" hanja="0" japanese="0" other="0" symbol="0" user="0"/>'
        f'</hh:charPr>'
        f'<hh:charPr id="1" height="1000" textColor="#000000" shadeColor="none" useFontSpace="0" useKerning="0" symMark="NONE" borderFillIDRef="1">'
        f'<hh:fontRef hangul="0" latin="0" hanja="0" japanese="0" other="0" symbol="0" user="0"/>'
        f'<hh:ratio hangul="100" latin="100" hanja="100" japanese="100" other="100" symbol="100" user="100"/>'
        f'<hh:spacing hangul="0" latin="0" hanja="0" japanese="0" other="0" symbol="0" user="0"/>'
        f'<hh:relSz hangul="100" latin="100" hanja="100" japanese="100" other="100" symbol="100" user="100"/>'
        f'<hh:offset hangul="0" latin="0" hanja="0" japanese="0" other="0" symbol="0" user="0"/>'
        f'<hh:bold/>'
        f'</hh:charPr>'
        f'<hh:charPr id="2" height="1300" textColor="#000000" shadeColor="none" useFontSpace="0" useKerning="0" symMark="NONE" borderFillIDRef="1">'
        f'<hh:fontRef hangul="0" latin="0" hanja="0" japanese="0" other="0" symbol="0" user="0"/>'
        f'<hh:ratio hangul="100" latin="100" hanja="100" japanese="100" other="100" symbol="100" user="100"/>'
        f'<hh:spacing hangul="0" latin="0" hanja="0" japanese="0" other="0" symbol="0" user="0"/>'
        f'<hh:relSz hangul="100" latin="100" hanja="100" japanese="100" other="100" symbol="100" user="100"/>'
        f'<hh:offset hangul="0" latin="0" hanja="0" japanese="0" other="0" symbol="0" user="0"/>'
        f'<hh:bold/>'
        f'</hh:charPr>'
        f'</hh:charProperties>'
        f'<hh:tabProperties itemCnt="1"><hh:tabPr id="0" autoTabLeft="0" autoTabRight="0"/></hh:tabProperties>'
        f'<hh:numberings itemCnt="1"><hh:numbering id="1" start="0">'
        f'<hh:paraHead start="1" level="1" align="LEFT" useInstWidth="1" autoIndent="1" widthAdjust="0" textOffsetType="PERCENT" textOffset="50" numFormat="DIGIT" charPrIDRef="4294967295" checkable="0">^1.</hh:paraHead>'
        f'</hh:numbering></hh:numberings>'
        f'<hh:paraProperties itemCnt="2">'
        f'<hh:paraPr id="0" tabPrIDRef="0" condense="0" fontLineHeight="0" snapToGrid="1" suppressLineNumbers="0" checked="0">'
        f'<hh:align horizontal="LEFT" vertical="BASELINE"/>'
        f'<hh:heading type="NONE" idRef="0" level="0"/>'
        f'<hh:breakSetting breakLatinWord="KEEP_WORD" breakNonLatinWord="BREAK_WORD" widowOrphan="0" keepWithNext="0" keepLines="0" pageBreakBefore="0" lineWrap="BREAK"/>'
        f'<hh:autoSpacing eAsianEng="0" eAsianNum="0"/>'
        f'<hh:margin><hc:intent value="0" unit="HWPUNIT"/><hc:left value="0" unit="HWPUNIT"/><hc:right value="0" unit="HWPUNIT"/><hc:prev value="0" unit="HWPUNIT"/><hc:next value="100" unit="HWPUNIT"/></hh:margin>'
        f'<hh:lineSpacing type="PERCENT" value="135" unit="HWPUNIT"/>'
        f'<hh:border borderFillIDRef="1" offsetLeft="0" offsetRight="0" offsetTop="0" offsetBottom="0" connect="0" ignoreMargin="0"/>'
        f'</hh:paraPr>'
        f'<hh:paraPr id="1" tabPrIDRef="0" condense="0" fontLineHeight="0" snapToGrid="1" suppressLineNumbers="0" checked="0">'
        f'<hh:align horizontal="LEFT" vertical="BASELINE"/>'
        f'<hh:heading type="NONE" idRef="0" level="0"/>'
        f'<hh:breakSetting breakLatinWord="KEEP_WORD" breakNonLatinWord="BREAK_WORD" widowOrphan="0" keepWithNext="1" keepLines="0" pageBreakBefore="0" lineWrap="BREAK"/>'
        f'<hh:autoSpacing eAsianEng="0" eAsianNum="0"/>'
        f'<hh:margin><hc:intent value="0" unit="HWPUNIT"/><hc:left value="0" unit="HWPUNIT"/><hc:right value="0" unit="HWPUNIT"/><hc:prev value="400" unit="HWPUNIT"/><hc:next value="150" unit="HWPUNIT"/></hh:margin>'
        f'<hh:lineSpacing type="PERCENT" value="135" unit="HWPUNIT"/>'
        f'<hh:border borderFillIDRef="1" offsetLeft="0" offsetRight="0" offsetTop="0" offsetBottom="0" connect="0" ignoreMargin="0"/>'
        f'</hh:paraPr>'
        f'</hh:paraProperties>'
        f'<hh:styles itemCnt="1">'
        f'<hh:style id="0" type="PARA" name="바탕글" engName="Normal" paraPrIDRef="0" charPrIDRef="0" nextStyleIDRef="0" langID="1042" lockForm="0"/>'
        f'</hh:styles>'
        f'</hh:refList>'
        f'<hh:compatibleDocument targetProgram="HWP201X"><hh:layoutCompatibility/></hh:compatibleDocument>'
        f'<hh:docOption><hh:linkinfo path="" pageInherit="0" footnoteInherit="0"/></hh:docOption>'
        f'</hh:head>'
    )

    content_hpf = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes" ?>'
        '<opf:package xmlns:ha="http://www.hancom.co.kr/hwpml/2011/app" '
        'xmlns:hp="http://www.hancom.co.kr/hwpml/2011/paragraph" '
        'xmlns:hs="http://www.hancom.co.kr/hwpml/2011/section" '
        'xmlns:opf="http://www.idpf.org/2007/opf/" version="" unique-identifier="" id="">'
        '<opf:metadata><opf:title>온나라 접수 배정 규칙</opf:title><opf:language>ko</opf:language></opf:metadata>'
        '<opf:manifest>'
        '<opf:item id="header" href="Contents/header.xml" media-type="application/xml"/>'
        '<opf:item id="section0" href="Contents/section0.xml" media-type="application/xml"/>'
        '<opf:item id="settings" href="settings.xml" media-type="application/xml"/>'
        '</opf:manifest>'
        '<opf:spine><opf:itemref idref="header" linear="yes"/><opf:itemref idref="section0" linear="yes"/></opf:spine>'
        '</opf:package>'
    )

    settings_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes" ?>'
        '<ha:HWPApplicationSetting xmlns:ha="http://www.hancom.co.kr/hwpml/2011/app" '
        'xmlns:config="urn:oasis:names:tc:opendocument:xmlns:config:1.0">'
        '<ha:CaretPosition listIDRef="0" paraIDRef="0" pos="0"/>'
        '</ha:HWPApplicationSetting>'
    )

    container_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes" ?>'
        '<ocf:container xmlns:ocf="urn:oasis:names:tc:opendocument:xmlns:container" '
        'xmlns:hpf="http://www.hancom.co.kr/schema/2011/hpf">'
        '<ocf:rootfiles>'
        '<ocf:rootfile full-path="Contents/content.hpf" media-type="application/hwpml-package+xml"/>'
        '<ocf:rootfile full-path="Preview/PrvText.txt" media-type="text/plain"/>'
        '<ocf:rootfile full-path="META-INF/container.rdf" media-type="application/rdf+xml"/>'
        '</ocf:rootfiles></ocf:container>'
    )

    container_rdf = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes" ?>'
        '<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">'
        '<rdf:Description rdf:about=""><ns0:hasPart xmlns:ns0="http://www.hancom.co.kr/hwpml/2016/meta/pkg#" rdf:resource="Contents/header.xml"/></rdf:Description>'
        '<rdf:Description rdf:about="Contents/header.xml"><rdf:type rdf:resource="http://www.hancom.co.kr/hwpml/2016/meta/pkg#HeaderFile"/></rdf:Description>'
        '<rdf:Description rdf:about=""><ns0:hasPart xmlns:ns0="http://www.hancom.co.kr/hwpml/2016/meta/pkg#" rdf:resource="Contents/section0.xml"/></rdf:Description>'
        '<rdf:Description rdf:about="Contents/section0.xml"><rdf:type rdf:resource="http://www.hancom.co.kr/hwpml/2016/meta/pkg#SectionFile"/></rdf:Description>'
        '<rdf:Description rdf:about=""><rdf:type rdf:resource="http://www.hancom.co.kr/hwpml/2016/meta/pkg#Document"/></rdf:Description>'
        '</rdf:RDF>'
    )

    manifest_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes" ?>'
        '<odf:manifest xmlns:odf="urn:oasis:names:tc:opendocument:xmlns:manifest:1.0"/>'
    )

    version_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes" ?>'
        '<hv:HCFVersion xmlns:hv="http://www.hancom.co.kr/hwpml/2011/version" '
        'tagetApplication="WORDPROCESSOR" major="5" minor="1" micro="0" buildNumber="1" os="1" xmlVersion="1.4" application="Hancom Office Hangul"/>'
    )

    prv_text = "\n".join(preview_lines)[:2000]

    dst.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(dst, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("mimetype", "application/hwp+zip", compress_type=zipfile.ZIP_STORED)
        zf.writestr("version.xml", version_xml.encode("utf-8"))
        zf.writestr("settings.xml", settings_xml.encode("utf-8"))
        zf.writestr("META-INF/container.xml", container_xml.encode("utf-8"))
        zf.writestr("META-INF/container.rdf", container_rdf.encode("utf-8"))
        zf.writestr("META-INF/manifest.xml", manifest_xml.encode("utf-8"))
        zf.writestr("Contents/content.hpf", content_hpf.encode("utf-8"))
        zf.writestr("Contents/header.xml", header_xml.encode("utf-8"))
        zf.writestr("Contents/section0.xml", section_xml.encode("utf-8"))
        zf.writestr("Preview/PrvText.txt", prv_text.encode("utf-8"))


def main():
    parser = argparse.ArgumentParser(description="routing_rules.md 열람용 파일 내보내기 (비덮어쓰기, {YYMMDD} 지원)")
    parser.add_argument("input_md", help="원본 routing_rules.md 경로")
    parser.add_argument("output_path", help="저장할 열람용 파일 경로 ({YYMMDD} 치환 가능)")
    parser.add_argument("--format", choices=["md", "xlsx", "hwpx"], default=None)
    parser.add_argument("--overwrite", action="store_true", help="기존 파일이 있어도 덮어쓰기")
    args = parser.parse_args()

    src = Path(args.input_md)
    if not src.exists():
        print(f"ERROR: Source file not found: {src}")
        sys.exit(1)

    dst = resolve_non_overwriting_path(args.output_path, overwrite=args.overwrite)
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
