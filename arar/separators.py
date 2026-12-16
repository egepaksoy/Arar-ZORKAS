# Arar — Geliştiren: ZORKAS A.Ş.
"""Separator sheets: coloured paper put between documents while scanning.

A separator carries no writing: it is blank or holds barcode bars only. It is
recognised by its coloured paper and by having no ink other than bars, so no
particular colour, barcode or layout is required.
"""
import cv2
import numpy as np

WORK_DPI = 200          # bars of fine barcodes stay apart at this resolution
CHECK_DPI = 50          # the quick paper colour check needs no detail
MARGIN = .08            # share of each side ignored: scanner edges, shadows, punch holes
MIN_CHROMA = 30         # coloured paper: max-min of the paper's median RGB (0-255)
GRAY_PAPER = (70, 200)  # coloured paper scanned in grayscale is darker than white paper
MIN_PAPER_SHARE = .7    # this much of the sheet must have the paper colour
PAPER_DISTANCE = 60     # per-channel distance still counted as the paper colour
INK_CONTRAST = 45       # ink is this much darker than the paper around it (0-255)
SHADE_LIMIT = 50        # gentle shading of the paper is allowed up to this (0-255)
BACKGROUND_DPI = 50     # resolution of the paper background estimate
MIN_MARK_MM2 = .25      # smaller dark spots are dust, not writing
MAX_MARKS = 3           # marks outside the bars still accepted (dust, a stray dot)
MAX_MARK_AREA_MM2 = 3   # total area of those marks; one printed letter is already more


def _crop(image):
    h, w = image.shape[:2]
    y, x = int(h*MARGIN), int(w*MARGIN)
    return image[y:h-y, x:w-x]


def _luminance(rgb):
    return float(.299*rgb[0]+.587*rgb[1]+.114*rgb[2])


def paper_colour(rgb, dpi):
    """Median paper colour of the sheet, or None when it is white or near-white paper."""
    step = max(1, int(dpi/CHECK_DPI))
    sample = _crop(rgb[::step, ::step])
    if sample.size == 0:
        return None
    paper = np.median(sample.reshape(-1, 3), axis=0)
    chroma = float(paper.max()-paper.min())
    luminance = _luminance(paper)
    if chroma < MIN_CHROMA and not GRAY_PAPER[0] <= luminance <= GRAY_PAPER[1]:
        return None
    if luminance < GRAY_PAPER[0]:
        return None  # a dark or black page is not paper colour
    share = float(np.mean(np.abs(sample.astype(np.int16)-paper.astype(np.int16)).max(axis=2) <= PAPER_DISTANCE))
    if share < MIN_PAPER_SHARE:
        return None
    return paper


def bar_zones(ink, mm):
    """Boxes (x0, y0, x1, y1) of barcode-like zones: tall vertical strokes close together."""
    tall = max(3, int(round(4*mm)))
    strokes = cv2.morphologyEx(ink, cv2.MORPH_OPEN, np.ones((tall, 1), np.uint8))
    gap = max(3, int(round(6*mm)))
    joined = cv2.morphologyEx(strokes, cv2.MORPH_CLOSE, np.ones((1, gap), np.uint8))
    count, _, stats, _ = cv2.connectedComponentsWithStats(joined, connectivity=8)
    zones = []
    for x, y, w, h, _ in stats[1:count]:
        if w < 10*mm or h < tall:
            continue
        inner = ink[y+h//6:y+h-h//6, x:x+w] > 0
        fill = inner.mean(axis=0)
        # Each column of a symbol is mostly bar or mostly space.
        regularity = float(np.mean(np.abs(fill-.5)*2))
        if regularity < .5 or not .15 < float(np.mean(fill > .5)) < .9:
            continue
        zones.append((int(x), int(y), int(x+w), int(y+h)))
    return zones


def is_separator(rgb, dpi):
    """Whether a rendered page (RGB array at ``dpi``) is a coloured separator sheet.

    The paper must be coloured, and apart from barcode bars (with at most a
    line of digits right next to them) the sheet must carry no ink.
    """
    paper = paper_colour(rgb, dpi)
    if paper is None:
        return False
    factor = min(1., WORK_DPI/dpi)
    image = cv2.resize(rgb, None, fx=factor, fy=factor, interpolation=cv2.INTER_AREA) if factor < 1 else rgb
    mm = dpi*factor/25.4
    gray = cv2.cvtColor(_crop(image), cv2.COLOR_RGB2GRAY)
    # The paper around each point: thin dark strokes (letters, bars) are
    # closed over, gentle shading is kept.
    scale = min(1., BACKGROUND_DPI/(dpi*factor))
    small = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    size = max(3, int(round(8*mm*scale)) | 1)
    background = cv2.morphologyEx(small, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (size, size)))
    background = cv2.resize(cv2.blur(background, (size, size)), (gray.shape[1], gray.shape[0]),
                            interpolation=cv2.INTER_LINEAR).astype(np.int16)
    gray = gray.astype(np.int16)
    ink = (gray < background-INK_CONTRAST).astype(np.uint8)
    # Larger areas that are not the paper colour (a picture, a sticker) are content too.
    content = ink | (np.abs(background-int(_luminance(paper))) > SHADE_LIMIT).astype(np.uint8)
    for x0, y0, x1, y1 in bar_zones(ink, mm):
        # Human-readable digits may sit just above or below the bars.
        pad_x, pad_y = int(3*mm), int(8*mm)
        content[max(0, y0-pad_y):y1+pad_y, max(0, x0-pad_x):x1+pad_x] = 0
    count, _, stats, _ = cv2.connectedComponentsWithStats(content, connectivity=8)
    areas = stats[1:count, cv2.CC_STAT_AREA]/(mm*mm)
    marks = areas[areas >= MIN_MARK_MM2]
    return len(marks) <= MAX_MARKS and float(marks.sum()) <= MAX_MARK_AREA_MM2
