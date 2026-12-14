"""Compact edge templates, independent of dashboard illumination colour."""
from PIL import Image, ImageChops, ImageFilter, ImageOps
from io import BytesIO
from pathlib import Path
import math
import json

index = Path(__file__).with_name("profiles.json")


def signature(data):
    im = Image.open(BytesIO(data))
    im.draft("RGB", (850, 480))
    im = ImageOps.exif_transpose(im).convert("L").resize((384, 216))
    blurred = im.filter(ImageFilter.GaussianBlur(5))
    edges = ImageChops.difference(im, blurred).resize((32, 18), Image.Resampling.BOX)
    return list(edges.tobytes())


def similarity(a, b):
    # Compare local detail after centering, allowing a small camera shift.
    best = 0
    for dy in range(-1, 2):
        for dx in range(-2, 3):
            pairs = [(a[i], b[i+dy*32+dx]) for y in range(1,17)
                     for i in range(y*32+2, y*32+30)]
            x, y = zip(*pairs)
            n = len(x)
            xx = n*sum(t*t for t in x)-sum(x)**2
            yy = n*sum(t*t for t in y)-sum(y)**2
            xy = n*sum(u*v for u,v in pairs)-sum(x)*sum(y)
            best = max(best, xy/math.sqrt(max(1, xx*yy)))
    return best


def match(data, exclude=None):
    if not data or not index.exists():
        return "", 0, ""
    sig = signature(data)
    scores, nearest = {}, {}
    for name, profile, ref in json.loads(index.read_text()):
        if name != exclude:
            score = similarity(sig, ref)
            if score > scores.get(profile, 0):
                scores[profile], nearest[profile] = score, name
    if not scores:
        return "", 0, ""
    best = max(scores, key=scores.get)
    score = scores.pop(best)
    if score < .58 or score-max(scores.values(), default=0) < .12:
        return "", score, ""
    return best, score, nearest[best]


if __name__ == "__main__":
    refs = []
    for path in sorted(Path("/photos").glob("*.jp*g")):
        for prefix, profile in [("EspaceIV","iv"), ("EspaceV","v"), ("Laguna","laguna")]:
            if path.stem.startswith(prefix):
                refs.append((path.name, profile, signature(path.read_bytes())))
                break
    if not refs:
        raise SystemExit("Keine Referenzen")
    index.write_text(json.dumps(refs))
    for name, profile, _ in refs:
        result, score, _ = match((Path("/photos")/name).read_bytes(), exclude=name)
        print(name, result or "?", round(score, 2))

# Normalized instrument locations (per mille), no mileage stored.
WINDOWS = {
    "Laguna": (600,505,33,17),
    "EspaceIV1": (380,445,48,22), "EspaceIV2": (187,490,118,55),
    "EspaceIV3": (280,505,115,53), "EspaceIV4": (347,492,70,34),
    "EspaceV1": (420,496,206,39), "EspaceV2": (530,541,43,22),
    "EspaceV3": (410,672,50,26), "EspaceV4": (390,658,50,26),
    "EspaceV5": (418,652,50,27), "EspaceV6": (432,612,48,25),
    "EspaceV7": (431,626,48,25),
}


def segments(crop):
    # Sample the seven strokes of each digit on the Espace IV LCD.
    masks = ["1111110","0110000","1101101","1111001","0110011",
             "1011011","1011111","1110000","1111111","1111011"]
    points = [(24,9),(40,22),(40,49),(24,63),(8,49),(8,22),(24,36)]
    result = ""
    for i in range(6):
        readings = []
        for x,y in points:
            x += 16 + i*48
            values = sorted(crop.crop((x-6,y-6,x+6,y+6)).tobytes())
            readings.append(sum(values[:24])/24)
        if any(105 < value < 135 for value in readings):
            return ""
        mask = "".join("1" if value < 120 else "0" for value in readings)
        if mask not in masks:
            return ""
        result += str(masks.index(mask))
    return result


def digits(data, ref):
    window = WINDOWS.get(Path(ref).stem)
    if not window:
        return ""
    im = Image.open(BytesIO(data)).convert("L")
    x,y,w,h = window
    crop = im.crop(tuple(round(n*size/1000) for n,size in zip(
        (x-w/2,y-h/2,x+w/2,y+h/2), im.size*2)))
    crop = ImageOps.invert(ImageOps.autocontrast(crop.resize((320,72)), cutoff=2))
    if ref.startswith("EspaceIV"):
        value = segments(crop)
        if value:
            return value
    variants = [crop]
    if ref.startswith("EspaceV"):
        variants.append(crop.rotate(-2, fillcolor=255).resize((255,80)))
    return next((value for image in variants if (value := read_digits(image))), "")


def read_digits(crop):
    import re
    import subprocess
    hits = []
    for threshold in (None, 100, 145):
        sample = crop if threshold is None else crop.point(lambda t: 255 if t>threshold else 0)
        buf = BytesIO()
        ImageOps.expand(sample, 20, 255).save(buf,"PNG")
        value = subprocess.run(["tesseract","stdin","stdout","--psm","7","-c",
                                "tessedit_char_whitelist=0123456789"], input=buf.getvalue(),
                               capture_output=True, timeout=5).stdout.decode().strip()
        if re.fullmatch(r"[0-9]{6}",value):
            hits.append(value)
    return hits[0] if len(hits)>=2 and len(set(hits))==1 else ""
