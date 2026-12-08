"""Compose reviewed PDF regions in display-space points (top-left origin)."""
from contextlib import closing
import argparse
import json
import math
from pathlib import Path

import pypdfium2 as pdfium
from PIL import Image


def compose(pdf_path, layout, output):
    scale = float(layout.get("scale", 2))
    if not math.isfinite(scale) or scale <= 0:
        raise ValueError("scale must be positive")

    def pixels(values):
        return tuple(round(v * scale) for v in values)

    pieces = []
    with pdfium.PdfDocument(pdf_path) as doc:
        for item in layout["pieces"]:
            number = item["page"]
            if not 1 <= number <= len(doc):
                raise ValueError(f"Unknown page: {number}")
            with closing(doc[number - 1]) as page:
                with closing(page.render(scale=scale)) as bitmap:
                    image = bitmap.to_pil()
                    l, t, r, b = pixels(item["crop"])
                    if not (0 <= l < r <= image.width and 0 <= t < b <= image.height):
                        raise ValueError(f"Crop outside page {number}")
                    xy = pixels(item["at"])
                    if min(xy) < 0:
                        raise ValueError("Negative canvas position")
                    pieces.append((image.crop((l, t, r, b)).convert("RGBA"), xy))
    if not pieces:
        raise ValueError("No regions selected")
    width = max(x + im.width for im, (x, y) in pieces)
    height = max(y + im.height for im, (x, y) in pieces)
    canvas = Image.new("RGBA", (width, height))
    for im, xy in pieces:
        canvas.alpha_composite(im, xy)
    with Path(output).open("xb") as stream:
        canvas.save(stream, "PNG")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf", type=Path)
    parser.add_argument("layout", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    compose(args.pdf, json.loads(args.layout.read_text("utf-8-sig")), args.output)
