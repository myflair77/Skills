"""HWPX 업무분장표(사무인계인수서 등) 텍스트·표 추출 도구."""
import sys
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path


def local_tag(el):
    return el.tag.split("}")[-1]


def extract_text_from_p(p_el):
    return "".join(elem.text for elem in p_el.iter() if local_tag(elem) == "t" and elem.text).strip()


def extract_node(node, out_lines):
    for child in node:
        t = local_tag(child)
        if t == "tbl":
            out_lines.append("")
            out_lines.append("[TABLE START]")
            for tr in child:
                if local_tag(tr) == "tr":
                    cells = []
                    for tc in tr:
                        if local_tag(tc) == "tc":
                            cell_lines = []
                            for sub in tc:
                                if local_tag(sub) == "subList":
                                    for p in sub:
                                        if local_tag(p) == "p":
                                            txt = extract_text_from_p(p)
                                            if txt:
                                                cell_lines.append(txt)
                                        elif local_tag(p) == "tbl":
                                            nested = []
                                            extract_node(sub, nested)
                                            cell_lines.extend(nested)
                            cells.append(" / ".join(cell_lines))
                    out_lines.append(" | ".join(cells))
            out_lines.append("[TABLE END]")
            out_lines.append("")
        elif t == "p":
            has_tbl = any(local_tag(sub) == "tbl" for sub in child.iter())
            if has_tbl:
                for sub in child:
                    if local_tag(sub) == "run":
                        for rsub in sub:
                            rt = local_tag(rsub)
                            if rt == "t" and rsub.text and rsub.text.strip():
                                out_lines.append(rsub.text.strip())
                            elif rt == "tbl":
                                extract_node(sub, out_lines)
                    elif local_tag(sub) == "tbl":
                        extract_node(child, out_lines)
            else:
                txt = extract_text_from_p(child)
                if txt:
                    out_lines.append(txt)
        else:
            extract_node(child, out_lines)


def main():
    if len(sys.argv) < 3:
        print("Usage: python parse_hwpx.py <input.hwpx> <output.txt>")
        sys.exit(1)

    hwpx_path = Path(sys.argv[1])
    out_path = Path(sys.argv[2])
    if not hwpx_path.exists():
        print(f"ERROR: File not found: {hwpx_path}")
        sys.exit(1)

    out_lines = []
    with zipfile.ZipFile(hwpx_path, "r") as zf:
        sections = sorted(
            n for n in zf.namelist() if n.startswith("Contents/section") and n.endswith(".xml")
        )
        for sec in sections:
            out_lines.append(f"===== {sec} =====")
            root = ET.fromstring(zf.read(sec))
            extract_node(root, out_lines)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(out_lines), encoding="utf-8")
    print(f"OK: extracted {len(out_lines)} lines -> {out_path}")


if __name__ == "__main__":
    main()
