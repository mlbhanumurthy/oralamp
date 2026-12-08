"""Fixed vocabularies, image checks and the transparent priority rule."""
import io

from PIL import Image, UnidentifiedImageError

# Order matters: it is the order the views are shown, sent to the model and printed in reports.
VIEWS = [
    ("upper_lip_gums", "Upper lip and upper gums"),
    ("lower_lip_gums", "Lower lip and lower gums"),
    ("left_cheek", "Inside of left cheek"),
    ("right_cheek", "Inside of right cheek"),
    ("tongue_top", "Top and sides of tongue"),
    ("tongue_under", "Under the tongue and floor of mouth"),
    ("palate", "Roof of mouth (palate)"),
]
VIEW_KEYS = [k for k, _ in VIEWS]
VIEW_LABELS = dict(VIEWS)

DURATIONS = {
    "none": "No lesion noticed",
    "lt_2w": "Less than 2 weeks",
    "2_3w": "2 to 3 weeks",
    "gt_3w": "More than 3 weeks",
}

HABITS = {
    "tobacco_chewing": "Chewing tobacco",
    "smoking": "Smoking (cigarettes, bidi)",
    "areca_betel": "Areca nut / betel quid",
    "gutka_pan_masala": "Gutka / pan masala",
    "alcohol": "Alcohol",
    "none": "None of these",
}

ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png"}
MIN_SIDE = 200
MAX_SIDE = 10000


def parse_habits(values):
    """values: list of strings (may contain comma-separated items). Returns (habits, error)."""
    items = []
    for v in values:
        items.extend(p.strip() for p in str(v).split(",") if p.strip())
    items = list(dict.fromkeys(items))
    if not items:
        return None, "habits_required"
    if any(i not in HABITS for i in items):
        return None, "habits_invalid"
    if "none" in items and len(items) > 1:
        return None, "habits_none_exclusive"
    return items, None


def check_image(filename, data, max_bytes):
    """Returns (format, error_code). Accepts only real JPEG/PNG files."""
    name = (filename or "").lower()
    if not any(name.endswith(ext) for ext in ALLOWED_EXTENSIONS):
        return None, "image_type"
    if not data:
        return None, "image_missing"
    if len(data) > max_bytes:
        return None, "image_too_large"
    if data[:3] == b"\xff\xd8\xff":
        expected = "JPEG"
    elif data[:8] == b"\x89PNG\r\n\x1a\n":
        expected = "PNG"
    else:
        return None, "image_type"
    try:
        with Image.open(io.BytesIO(data)) as img:
            img.verify()
        with Image.open(io.BytesIO(data)) as img:
            if img.format != expected:
                return None, "image_type"
            width, height = img.size
            img.convert("RGB").load()
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError):
        return None, "image_unreadable"
    if min(width, height) < MIN_SIDE:
        return None, "image_too_small"
    if max(width, height) > MAX_SIDE:
        return None, "image_too_big_dimensions"
    return expected, None


def screening_priority(any_model_flag, lesion_duration, habits):
    """Transparent rule, not a validated risk score.

    high:     any per-view model flag, or a lesion reported for more than three weeks
    elevated: reported risk habits without a high-priority indicator
    routine:  otherwise
    """
    if any_model_flag or lesion_duration == "gt_3w":
        return "high"
    if any(h != "none" for h in habits):
        return "elevated"
    return "routine"
