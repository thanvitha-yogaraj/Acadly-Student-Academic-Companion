
from pathlib import Path
import re
import shutil
import os

from PIL import Image, ImageOps, ImageFilter


# ==================================================
# 1. TESSERACT CONFIGURATION
# ==================================================

def configure_tesseract():

    import pytesseract

    tesseract_path = shutil.which("tesseract")

    if not tesseract_path:

        default_path = (
            r"C:\Program Files\Tesseract-OCR\tesseract.exe"
        )

        if os.path.exists(default_path):
            tesseract_path = default_path

    if not tesseract_path:

        raise FileNotFoundError(
            "Tesseract OCR was not found. "
            "Please install Tesseract OCR."
        )

    pytesseract.pytesseract.tesseract_cmd = tesseract_path

    return pytesseract


# ==================================================
# 2. IMAGE PREPROCESSING
# ==================================================

def preprocess_timetable_image(image):

    image = image.convert("RGB")

    width, height = image.size

    image = image.resize(
        (width * 2, height * 2),
        Image.Resampling.LANCZOS
    )

    image = ImageOps.grayscale(image)

    image = ImageOps.autocontrast(image)

    image = image.filter(
        ImageFilter.SHARPEN
    )

    return image


# ==================================================
# 3. OCR TEXT EXTRACTION
# ==================================================

def read_image_text(image, pytesseract):

    processed_image = preprocess_timetable_image(image)

    configurations = [
        "--oem 3 --psm 6",
        "--oem 3 --psm 11",
    ]

    results = []

    for config in configurations:

        text = pytesseract.image_to_string(
            processed_image,
            config=config
        )

        if text.strip():
            results.append(text)

    if not results:
        return ""

    return max(
        results,
        key=lambda value: sum(
            character.isalnum()
            for character in value
        )
    )


# ==================================================
# 4. EXTRACT TEXT FROM IMAGE OR PDF
# ==================================================

def extract_timetable_text(uploaded_file):

    pytesseract = configure_tesseract()

    suffix = Path(uploaded_file.name).suffix.lower()

    uploaded_file.seek(0)

    if suffix == ".pdf":

        from pdf2image import convert_from_bytes

        file_bytes = uploaded_file.read()

        try:

            pages = convert_from_bytes(
                file_bytes,
                dpi=300
            )

        except Exception as exc:

            raise RuntimeError(
                "Could not read PDF. "
                "Please check Poppler installation."
            ) from exc

        extracted_pages = []

        for page in pages:

            text = read_image_text(
                page,
                pytesseract
            )

            extracted_pages.append(text)

        return "\n".join(extracted_pages)

    elif suffix in [
        ".jpg",
        ".jpeg",
        ".png",
        ".bmp",
        ".tiff",
        ".webp"
    ]:

        image = Image.open(uploaded_file)

        return read_image_text(
            image,
            pytesseract
        )

    else:

        raise ValueError(
            "Unsupported file. Upload JPG, PNG or PDF."
        )


# ==================================================
# 5. IDENTIFY WEEKDAYS
# ==================================================

def identify_timetable_days(extracted_text):

    day_patterns = {

        "Monday": r"\bMON(?:DAY)?\b",

        "Tuesday": r"\bTUE(?:SDAY)?\b",

        "Wednesday": r"\bWED(?:NESDAY)?\b",

        "Thursday": r"\bTHU(?:RSDAY)?\b",

        "Friday": r"\bFRI(?:DAY)?\b",

        "Saturday": r"\bSAT(?:URDAY)?\b",

        "Sunday": r"\bSUN(?:DAY)?\b",

    }

    found_days = []

    for day, pattern in day_patterns.items():

        if re.search(
            pattern,
            extracted_text,
            re.IGNORECASE
        ):

            found_days.append(day)

    return found_days


# ==================================================
# 6. IDENTIFY SUBJECT CODES
# ==================================================

def identify_subject_codes(extracted_text):

    text = extracted_text.upper()

    text = re.sub(r"[\t]+", " ", text)

    subject_patterns = {

        "SEPM": (
            r"\bSEPM\b"
            r"|SOFTWARE\s+ENGINEERING"
        ),

        "CN LAB": (
            r"\bCN[\s-]*LAB\b"
            r"|COMPUTER\s+NETWORKS?\s+LAB"
        ),

        "CN": (
            r"\bCN\b(?![\s-]*LAB\b)"
            r"|COMPUTER\s+NETWORKS?\b"
        ),

        "TOC": (
            r"\bTOC\b"
            r"|THEORY\s+OF\s+COMPUTATION"
        ),

        "DV LAB": (
            r"\bDV[\s-]*LAB\b"
            r"|DATA\s+VISUALIZATION\s+LAB"
        ),

        "DSS": (
            r"\bDSS\b"
            r"|DISTRIBUTED\s+SYSTEMS?"
        ),

        "MP": (
            r"\bMP\b"
            r"|MINI\s+PROJECT"
        ),

        "RM": (
            r"\bRM\b"
            r"|RESEARCH\s+METHODOLOGY"
        ),

        "EWS": (
            r"\bEWS\b"
            r"|ENVIRONMENTAL\s+STUDIES"
        ),

        "PE": (
            r"\bPE\b"
            r"|PHYSICAL\s+EDUCATION"
        ),

    }

    found_subjects = []

    for code, pattern in subject_patterns.items():

        if re.search(
            pattern,
            text,
            re.IGNORECASE
        ):

            found_subjects.append(code)

    return found_subjects


# ==================================================
# 7. IDENTIFY BATCHES
# ==================================================

def identify_timetable_batches(extracted_text):

    text = extracted_text.upper()

    batches = []

    if re.search(
        r"\bB1\b|\bBATCH\s*1\b",
        text
    ):

        batches.append("Batch 1")

    if re.search(
        r"\bB2\b|\bBATCH\s*2\b",
        text
    ):

        batches.append("Batch 2")

    return batches


# ==================================================
# 8. COMPLETE OCR SUMMARY
# ==================================================

def get_timetable_summary(extracted_text):

    return {

        "days": identify_timetable_days(
            extracted_text
        ),

        "subjects": identify_subject_codes(
            extracted_text
        ),

        "batches": identify_timetable_batches(
            extracted_text
        ),

    }
