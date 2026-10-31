"""Train a small CPU U-Net panel-segmentation baseline from public-domain boxes."""
import argparse
import random
import sys
from pathlib import Path

import cv2
import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F
from torch.utils.data import Dataset, DataLoader

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


class PanelDataset(Dataset):
    def __init__(self, rows, size=192, train=False):
        self.rows = rows
        self.size = size
        self.train = train

    def __len__(self):
        return len(self.rows)

    def __getitem__(self, index):
        image_path, mask_path = self.rows[index]
        image = cv2.imread(image_path)
        mask = cv2.imread(mask_path, cv2.IMREAD_GRAYSCALE)
        if image is None or mask is None:
            raise FileNotFoundError(f"Missing pair: {image_path}, {mask_path}")
        image = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
        image = cv2.resize(image, (self.size, self.size), interpolation=cv2.INTER_AREA)
        mask = cv2.resize(mask, (self.size, self.size), interpolation=cv2.INTER_NEAREST)
        if self.train and random.random() < 0.5:
            image = cv2.flip(image, 1)
            mask = cv2.flip(mask, 1)
        image = image.astype(np.float32) / 255.0
        mask = (mask > 127).astype(np.float32)
        return (
            torch.from_numpy(image.transpose(2, 0, 1)),
            torch.from_numpy(mask[None]),
        )


class ConvBlock(nn.Module):
    def __init__(self, in_channels, out_channels):
        super().__init__()
        self.net = nn.Sequential(
            nn.Conv2d(in_channels, out_channels, 3, padding=1, bias=False),
            nn.BatchNorm2d(out_channels), nn.ReLU(inplace=True),
            nn.Conv2d(out_channels, out_channels, 3, padding=1, bias=False),
            nn.BatchNorm2d(out_channels), nn.ReLU(inplace=True),
        )

    def forward(self, x):
        return self.net(x)


class SmallUNet(nn.Module):
    def __init__(self):
        super().__init__()
        self.down1 = ConvBlock(3, 24)
        self.down2 = ConvBlock(24, 48)
        self.down3 = ConvBlock(48, 96)
        self.bottleneck = ConvBlock(96, 160)
        self.up3 = ConvBlock(160 + 96, 96)
        self.up2 = ConvBlock(96 + 48, 48)
        self.up1 = ConvBlock(48 + 24, 24)
        self.head = nn.Conv2d(24, 1, 1)

    def forward(self, x):
        d1 = self.down1(x)
        d2 = self.down2(F.max_pool2d(d1, 2))
        d3 = self.down3(F.max_pool2d(d2, 2))
        b = self.bottleneck(F.max_pool2d(d3, 2))
        u3 = self.up3(torch.cat([F.interpolate(b, size=d3.shape[-2:], mode="bilinear", align_corners=False), d3], 1))
        u2 = self.up2(torch.cat([F.interpolate(u3, size=d2.shape[-2:], mode="bilinear", align_corners=False), d2], 1))
        u1 = self.up1(torch.cat([F.interpolate(u2, size=d1.shape[-2:], mode="bilinear", align_corners=False), d1], 1))
        return self.head(u1)


def read_rows(root, split):
    path = Path(root) / f"{split}.txt"
    rows = []
    if not path.exists():
        return rows
    for line in path.read_text(encoding="utf-8").splitlines():
        if "\t" in line:
            image, mask = line.split("\t", 1)
            rows.append((image, mask))
    return rows


def dice_loss(logits, target):
    probs = torch.sigmoid(logits)
    intersection = (probs * target).sum(dim=(1, 2, 3))
    union = probs.sum(dim=(1, 2, 3)) + target.sum(dim=(1, 2, 3))
    return 1 - ((2 * intersection + 1e-6) / (union + 1e-6)).mean()


@torch.no_grad()
def evaluate(model, loader):
    model.eval()
    intersection = union = 0.0
    for images, masks in loader:
        probs = (torch.sigmoid(model(images)) > 0.5).float()
        intersection += (probs * masks).sum().item()
        union += ((probs + masks) > 0).sum().item()
    return intersection / max(1.0, union)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--comix", default="datasets/comix_masks")
    parser.add_argument("--comicscene", default="datasets/comicscene_masks")
    parser.add_argument("--output", default="models/panel_unet_baseline.pt")
    parser.add_argument("--size", type=int, default=192)
    parser.add_argument("--epochs", type=int, default=8)
    parser.add_argument("--limit", type=int, default=900)
    parser.add_argument("--batch", type=int, default=8)
    args = parser.parse_args()
    random.seed(42)
    torch.manual_seed(42)

    train_rows = read_rows(args.comix, "train") + read_rows(args.comicscene, "train")
    val_rows = read_rows(args.comicscene, "val") + read_rows(args.comix, "val")
    test_rows = read_rows(args.comicscene, "test") + read_rows(args.comix, "test")
    random.shuffle(train_rows)
    train_rows = train_rows[:args.limit]
    print({"train": len(train_rows), "val": len(val_rows), "test": len(test_rows)})
    if not train_rows or not val_rows:
        raise ValueError("No training/validation rows found.")

    train_loader = DataLoader(PanelDataset(train_rows, args.size, True), batch_size=args.batch,
                              shuffle=True, num_workers=0)
    val_loader = DataLoader(PanelDataset(val_rows, args.size), batch_size=args.batch,
                            shuffle=False, num_workers=0)
    test_loader = DataLoader(PanelDataset(test_rows, args.size), batch_size=args.batch,
                             shuffle=False, num_workers=0)
    model = SmallUNet()
    optimizer = torch.optim.AdamW(model.parameters(), lr=1e-3, weight_decay=1e-4)
    best = -1.0
    for epoch in range(args.epochs):
        model.train()
        running = 0.0
        for images, masks in train_loader:
            optimizer.zero_grad(set_to_none=True)
            logits = model(images)
            loss = F.binary_cross_entropy_with_logits(logits, masks) + dice_loss(logits, masks)
            loss.backward()
            optimizer.step()
            running += loss.item()
        iou = evaluate(model, val_loader)
        print(f"epoch {epoch + 1}/{args.epochs} loss={running / max(1, len(train_loader)):.4f} val_iou={iou:.4f}")
        if iou > best:
            best = iou
            Path(args.output).parent.mkdir(parents=True, exist_ok=True)
            torch.save(model.state_dict(), args.output)
    print({"best_val_iou": best, "test_iou": evaluate(model, test_loader)})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
