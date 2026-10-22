"""Subject cutout module using rembg (MIT license)."""
import logging
import os
from PIL import Image

logger = logging.getLogger(__name__)

def remove_background(image_path: str, output_path: str) -> str:
    """Remove background from image to isolate main subject using rembg."""
    if not os.path.exists(image_path):
        raise FileNotFoundError(f"Image not found: {image_path}")

    try:
        from rembg import remove
        input_img = Image.open(image_path)
        output_img = remove(input_img)
        output_img.save(output_path, "PNG")
        return output_path
    except ImportError:
        logger.warning("rembg not installed; copying original image as fallback cutout.")
        input_img = Image.open(image_path)
        input_img.save(output_path, "PNG")
        return output_path
    except Exception as e:
        logger.warning(f"rembg removal failed: {e}. Falling back to original.")
        input_img = Image.open(image_path)
        input_img.save(output_path, "PNG")
        return output_path
