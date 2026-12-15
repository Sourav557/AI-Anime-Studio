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


MAX_PAGE_DIM = 2400  # cap rendered page size: detection downscales anyway,
# and uncapped 300+ DPI renders of poster-size pages blow up RAM/disk.


def pdf_to_images(pdf_path: str, output_root: str = None, dpi: int = 150) -> List[str]:
    """Render every PDF page to PNG and return the page paths in order.

    Pages are rendered at ``dpi`` but capped so the longest side is at most
    MAX_PAGE_DIM px. Note: this rasterizes every page up front; text-layer
    PDFs lose their embedded text (OCR/vision must re-read it).
    """
    dpi = max(72, min(300, int(dpi)))
    if output_root is None:
        from core.paths import data_dir
        output_root = os.path.join(data_dir(), "pdf_pages")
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
                scale = dpi / 72.0
                try:
                    page_w, page_h = page.get_size()
                    longest = max(page_w, page_h) * scale
                    if longest > MAX_PAGE_DIM:
                        scale *= MAX_PAGE_DIM / longest
                except Exception:
                    pass
                bitmap = page.render(scale=scale)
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
