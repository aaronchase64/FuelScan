"""Local PP-OCRv4 detection and recognition. Weights ship with RapidOCR."""
from functools import lru_cache
import re
import cv2
import numpy as np
from rapidocr_onnxruntime import RapidOCR


@lru_cache(maxsize=1)
def engine():
    cv2.setNumThreads(1)
    return RapidOCR(intra_op_num_threads=2, inter_op_num_threads=1,
                    det_limit_type="max", det_limit_side_len=1024)


def lines(data):
    image = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    result, _ = engine()(image, use_cls=False)
    # Group detected words by their vertical centers. This preserves price
    # columns and reconnects a separate "km" box to the correct number.
    boxes = []
    for points, text, score in result or ():
        xy = np.asarray(points)
        x, y = xy.mean(axis=0)
        height = np.linalg.norm(xy[0]-xy[3])
        boxes.append((y, x, height, text.strip(), score))
    rows = []
    for word in sorted(boxes):
        y, x, height, text, score = word
        if not rows or abs(y-rows[-1][0][0]) > .64*max(rows[-1][0][2], height):
            rows.append([])
        rows[-1].append(word)
    return [sorted(row, key=lambda w: w[1]) for row in rows]


def text(data, meter=False):
    output = []
    for row in lines(data):
        line = " ".join(w[3] for w in row)
        if meter:
            # Only complete odometer readings. Never concatenate trip digits.
            if not any(w[4] >= .85 and re.search(r"\d{4,7}", w[3]) for w in row):
                continue
            line = re.sub(r"(?<=\d)\s*[kK]\s*[mM]\b", " km", line)
        output.append(line)
    return "\n".join(output)
