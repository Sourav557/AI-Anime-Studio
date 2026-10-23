"""Render PDF chapters to page images for comic analysis."""
import logging
import os
import re
import site
import sys
from typing import List

logger = logging.getLogger(__name__)


def _load_pdfium():
    try:
        import pypdfium2 as pdfium  # type: ignore
        return pdfium
    except ImportError:
        user_site = site.getusersitepackages()
        if user_site and user_site not in sys.path and os.path.isdir(user_site):
            sys.path.append(user_site)
        try:
            import pypdfium2 as pdfium  # type: ignore
            return pdfium
        except ImportError as exc:
            raise RuntimeError(
                "PDF support requires pypdfium2. Install it with: "
                "venv\\Scripts\\python.exe -m pip install pypdfium2") from exc


def pdf_to_images(pdf_path: str, output_root: str = "samples/pdf_pages", dpi: int = 150) -> List[str]:
    """Render every PDF page to PNG and return the page paths in order."""
    if not os.path.exists(pdf_path):
        raise FileNotFoundError(f"PDF not found: {pdf_path}")
    pdfium = _load_pdfium()
    stem = re.sub(r"[^A-Za-z0-9_.-]+", "_", os.path.splitext(os.path.basename(pdf_path))[0])
    out_dir = os.path.join(output_root, stem)
    os.makedirs(out_dir, exist_ok=True)
    pages: List[str] = []
    try:
        pdf = pdfium.PdfDocument(pdf_path)
    except Exception as exc:
        raise RuntimeError(f"Could not open PDF {pdf_path}: {exc}") from exc
    try:
        for index in range(len(pdf)):
            page = pdf[index]
            try:
                bitmap = page.render(scale=dpi / 72.0)
                image = bitmap.to_pil()
                out_path = os.path.join(out_dir, f"page_{index + 1:03d}.png")
                image.save(out_path, format="PNG")
                pages.append(out_path)
            finally:
                page.close()
    finally:
        pdf.close()
    if not pages:
        raise ValueError(f"PDF contains no pages: {pdf_path}")
    logger.info("Rendered %d PDF pages from %s", len(pages), pdf_path)
    return pages
