"""Generate legal synthetic webtoon panel-segmentation data from public-domain panels."""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.perception.synthetic_webtoon import generate_dataset
from core.perception.segmentation import mask_to_boxes


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--panels", required=True, help="Folder of public-domain panel images")
    parser.add_argument("--output", default="samples/synthetic_webtoons")
    parser.add_argument("--count", type=int, default=20)
    parser.add_argument("--width", type=int, default=800)
    args = parser.parse_args()
    panels = sorted(
        str(path) for path in Path(args.panels).glob("*")
        if path.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp"))
    if not panels:
        print(f"No panel images found in {args.panels}")
        return 1
    manifest = generate_dataset(
        panels, args.output, count=args.count, width=args.width)
    print(manifest)
    # Validate that every mask reproduces its COCO boxes.
    import cv2
    import json
    output = Path(args.output)
    payload = json.loads((output / "annotations.json").read_text(encoding="utf-8"))
    by_image = {}
    for annotation in payload["annotations"]:
        by_image.setdefault(annotation["image_id"], []).append(annotation["bbox"])
    for image in payload["images"]:
        mask = cv2.imread(str(output / "masks" / image["mask_file"]), 0)
        boxes = mask_to_boxes(mask)
        assert len(boxes) == len(by_image.get(image["id"], [])), image["file_name"]
        assert image["width"] == mask.shape[1] and image["height"] == mask.shape[0]
    print(f"validated {len(payload['images'])} image/mask pairs")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
