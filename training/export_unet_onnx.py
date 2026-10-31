"""Export the local U-Net panel baseline to ONNX."""
import argparse
import sys
from pathlib import Path

import torch
import torch.nn as nn

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from training.train_unet_baseline import SmallUNet


class LogitsOnly(nn.Module):
    def __init__(self, model):
        super().__init__()
        self.model = model

    def forward(self, image):
        return self.model(image)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--checkpoint", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--size", type=int, default=160)
    args = parser.parse_args()
    model = SmallUNet()
    model.load_state_dict(torch.load(args.checkpoint, map_location="cpu"))
    model.eval()
    dummy = torch.randn(1, 3, args.size, args.size)
    torch.onnx.export(
        LogitsOnly(model), dummy, args.output,
        input_names=["image"], output_names=["logits"],
        dynamic_axes={"image": {0: "batch"}, "logits": {0: "batch"}},
        opset_version=17,
    )
    print(args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
