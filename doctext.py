"""Get plain text out of documents and cut it into passages."""
import re
import zipfile
from pathlib import Path
from xml.etree import ElementTree

TEXT_TYPES = {".txt", ".md", ".csv", ".tsv", ".log", ".rst"}
SUPPORTED = TEXT_TYPES | {".docx", ".pdf"}
MAX_BYTES = 30_000_000
MAX_CHARS = 1_000_000
MAX_PAGES = 500
WORD = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def _plain(path):
    data = path.read_bytes()
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16", "replace")
    if b"\x00" in data:
        raise ValueError("looks like a binary file")
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp1252", "replace")


def _docx(path):
    with zipfile.ZipFile(path) as archive:
        info = archive.getinfo("word/document.xml")
        if info.file_size > MAX_BYTES:
            raise ValueError("document is too large")
        tree = ElementTree.fromstring(archive.read(info))
    lines = []
    for paragraph in tree.iter(f"{WORD}p"):
        parts = []
        for node in paragraph.iter():
            if node.tag == f"{WORD}t":
                parts.append(node.text or "")
            elif node.tag in (f"{WORD}tab", f"{WORD}br"):
                parts.append(" ")
        lines.append("".join(parts))
    return "\n".join(lines)


def _pdf(path):
    try:
        from pypdf import PdfReader
    except ImportError:
        raise ValueError("PDF files need pypdf: python -m pip install pypdf") from None
    reader = PdfReader(path)
    pages, length = [], 0
    for number, page in enumerate(reader.pages):
        if number >= MAX_PAGES or length > MAX_CHARS:
            return "\n".join(pages), f"only the first {number} pages were read"
        text = page.extract_text() or ""
        pages.append(text)
        length += len(text)
    return "\n".join(pages), ""


def extract(path):
    """Return (text, note). Empty text means the file could not be read; the note says why."""
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix not in SUPPORTED:
        return "", "file type not supported"
    note = ""
    try:
        if path.stat().st_size > MAX_BYTES:
            return "", "file is larger than 30 MB"
        if suffix == ".pdf":
            text, note = _pdf(path)
        elif suffix == ".docx":
            text = _docx(path)
        else:
            text = _plain(path)
    except Exception as error:  # a damaged file must not stop the whole folder
        return "", f"could not be read: {error}"
    if len(text) > MAX_CHARS:
        text, note = text[:MAX_CHARS], f"only the first {MAX_CHARS:,} characters were read"
    if not text.strip():
        return "", "no text found (a scanned page needs OCR first)"
    return text, note


def chunks(text, size=1200, overlap=150):
    """Cut text into overlapping passages, preferring to cut at a line end or a space."""
    text = re.sub(r"[ \t\r\f\v]+", " ", text)
    text = re.sub(r"\s*\n\s*", "\n", text).strip()
    result, start = [], 0
    while start < len(text):
        end = min(start + size, len(text))
        if end < len(text):
            cut = max(text.rfind("\n", start + size // 2, end), text.rfind(" ", start + size // 2, end))
            if cut > 0:
                end = cut
        result.append(text[start:end].strip())
        if end >= len(text):
            break
        start = end - overlap
    return [c for c in result if c]


def files_in(folder):
    """Every ordinary file under the folder. Links, junctions and hidden folders are not followed."""
    import os
    folder = Path(folder)
    for base, directories, names in os.walk(folder):
        directories[:] = sorted(
            d for d in directories if not d.startswith(".")
            and not os.path.islink(os.path.join(base, d)) and not os.path.isjunction(os.path.join(base, d)))
        for name in sorted(names):
            path = Path(base) / name
            if not name.startswith((".", "~$")) and not path.is_symlink():
                yield path
