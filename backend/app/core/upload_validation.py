from io import BytesIO
from pathlib import Path
import warnings

from PIL import Image, ImageOps, UnidentifiedImageError
from pypdf import PdfReader
from pypdf.errors import PdfReadError
from pypdf.generic import IndirectObject

MAX_IMAGE_WIDTH = 4096
MAX_IMAGE_HEIGHT = 4096
MAX_IMAGE_PIXELS = 12_000_000
ALLOWED_LETTER_EXTENSIONS = {".jpg", ".jpeg", ".png", ".pdf"}


def _image_extension(contents: bytes) -> str | None:
    if contents.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if contents.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    return None


def _sanitize_image(contents: bytes, extension: str) -> bytes:
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            image = Image.open(BytesIO(contents))
            if image.width > MAX_IMAGE_WIDTH or image.height > MAX_IMAGE_HEIGHT:
                raise ValueError("Images must not exceed 4096 pixels in either dimension.")
            if image.width * image.height > MAX_IMAGE_PIXELS:
                raise ValueError("Images must not exceed 12 megapixels.")
            image.load()
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError, Image.DecompressionBombWarning) as error:
        raise ValueError("The uploaded image is invalid or too large to process.") from error

    image = ImageOps.exif_transpose(image)
    output = BytesIO()
    if extension == ".jpg":
        image.convert("RGB").save(output, format="JPEG", quality=90, optimize=True)
        return output.getvalue()
    image.save(output, format="PNG", optimize=True)
    return output.getvalue()


def _reject_active_pdf_content(pdf_reader: PdfReader) -> None:
    seen: set[tuple[int, int]] = set()

    def inspect(value):
        if isinstance(value, IndirectObject):
            reference = (value.idnum, value.generation)
            if reference in seen:
                return
            seen.add(reference)
            value = value.get_object()
        if isinstance(value, dict):
            if any(str(key) in {"/JS", "/JavaScript"} for key in value):
                raise ValueError("PDF certificates containing JavaScript are not accepted.")
            for item in value.values():
                inspect(item)
        elif isinstance(value, (list, tuple)):
            for item in value:
                inspect(item)

    inspect(pdf_reader.trailer.get("/Root"))


def _validate_pdf(contents: bytes) -> bytes:
    if not contents.startswith(b"%PDF-"):
        raise ValueError("The uploaded file does not contain a valid PDF signature.")
    try:
        reader = PdfReader(BytesIO(contents), strict=True)
        if reader.is_encrypted:
            raise ValueError("Encrypted PDF certificates are not accepted.")
        _reject_active_pdf_content(reader)
    except (PdfReadError, ValueError, EOFError) as error:
        if isinstance(error, ValueError) and str(error).startswith("PDF certificates"):
            raise
        if isinstance(error, ValueError) and str(error).startswith("Encrypted PDF"):
            raise
        raise ValueError("The uploaded PDF certificate is invalid or incomplete.") from error
    return contents


def sanitize_doctor_letter(filename: str | None, contents: bytes) -> tuple[str, bytes, str]:
    extension = Path(filename or "").suffix.lower()
    if extension not in ALLOWED_LETTER_EXTENSIONS:
        raise ValueError("Only JPEG, PNG, and PDF certificates are accepted.")

    detected_extension = _image_extension(contents)
    if detected_extension:
        if extension not in {detected_extension, ".jpeg" if detected_extension == ".jpg" else detected_extension}:
            raise ValueError("The file extension does not match the image content.")
        sanitized = _sanitize_image(contents, detected_extension)
        return detected_extension, sanitized, "image/jpeg" if detected_extension == ".jpg" else "image/png"

    if extension != ".pdf":
        raise ValueError("The file content does not match a supported image format.")
    return ".pdf", _validate_pdf(contents), "application/pdf"


def sanitize_face_image(filename: str | None, contents: bytes) -> tuple[str, bytes]:
    extension, sanitized, _ = sanitize_doctor_letter(filename, contents)
    if extension not in {".jpg", ".png"}:
        raise ValueError("Face enrollment accepts JPEG or PNG images only.")
    return extension, sanitized
