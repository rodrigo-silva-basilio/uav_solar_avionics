"""Translate the text of a cropped matplotlib PDF figure to Portuguese.

Each original text span is redacted (vector graphics are kept) and the new
text is written over it in DejaVu Serif at the same size.
"""
import pymupdf

FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf"


def spans(page):
    """(bbox, font size, writing direction) of every text span on a page."""
    out = []
    for b in page.get_text("rawdict")["blocks"]:
        for line in b.get("lines", []):
            for s in line["spans"]:
                out.append((pymupdf.Rect(s["bbox"]), s["size"], line["dir"]))
    return out


def relabel(src, dst, table):
    """Replace text spans on the first page of src and save the result to dst.

    table holds ((x, y), new_text, align) entries. (x, y) must fall inside
    exactly one span, and align is "l", "c" or "r".
    """
    doc = pymupdf.open(src)
    p = doc[0]
    sp = spans(p)
    jobs = []
    for (x0, y0), text, align in table:
        cand = [s for s in sp if s[0].contains(pymupdf.Point(x0, y0))]
        assert len(cand) == 1, (text, cand)
        r, size, d = cand[0]
        p.add_redact_annot(r + (-0.5, -0.5, 0.5, 0.5), fill=(1, 1, 1))
        jobs.append((r, size, d, text, align))
    p.apply_redactions(images=0, graphics=0, text=0)
    p.insert_font(fontname="dvs", fontfile=FONT)
    f = pymupdf.Font(fontfile=FONT)
    for r, size, d, text, align in jobs:
        w = f.text_length(text, fontsize=size)
        if abs(d[1]) > 0.5:  # rotated 90 degrees, reads bottom to top
            cy = (r.y0 + r.y1) / 2
            p.insert_text(pymupdf.Point(r.x1 - 0.25 * size, cy + w / 2), text,
                          fontname="dvs", fontsize=size, rotate=90)
        else:
            if align == "c":
                x = (r.x0 + r.x1) / 2 - w / 2
            elif align == "r":
                x = r.x1 - w
            else:
                x = r.x0
            p.insert_text(pymupdf.Point(x, r.y1 - 0.22 * size), text,
                          fontname="dvs", fontsize=size)
    doc.save(dst, garbage=4, deflate=True)
