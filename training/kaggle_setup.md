# Kaggle Setup for YOLOX Panel Training

You need a verified Kaggle account. A GPU is available for free, but sessions are
limited.

Ready-to-import notebook: [panel_yolox_kaggle.ipynb](panel_yolox_kaggle.ipynb).
Import it in Kaggle with **File → Import Notebook**.

## 1. Enable GPU

1. Open **kaggle.com → Code → New Notebook**.
2. Right sidebar → **Session options**.
3. **Accelerator**: `GPU T4 x2` (or `GPU P100`).
4. **Internet**: On.
5. Save.

Kaggle may ask for phone verification before enabling GPU and internet.

## 2. Prepare the dataset on Windows — NOT in Kaggle

**Run this in PowerShell on your PC.** Kaggle notebooks are Linux and cannot run
`venv\Scripts\python.exe`; pasting a PowerShell command there causes a
`SyntaxError`.

The public `comix-v0_1-pages-tiny` shards are the quickest labelled start:

```powershell
venv\Scripts\python.exe tools\prepare_comix.py `
  --tars E:\datasets\comix_tiny `
  --output E:\datasets\comix_coco `
  --source fasterrcnn
```

For native Manga109 XML, convert frames first:

```powershell
venv\Scripts\python.exe tools\prepare_manga109.py `
  --root E:\datasets\Manga109 `
  --output E:\datasets\manga109_coco.json
```

Then run the dataset converter:

```powershell
venv\Scripts\python.exe tools\prepare_panel_dataset.py `
  --images E:\datasets\Manga109\images `
  --coco E:\datasets\manga109_coco.json `
  --output E:\datasets\panel_coco `
  --categories panel `
  --group-regex "^([^/]+)/" `
  --val-ratio 0.15 `
  --test-ratio 0.15 `
  --format coco
```

Expected layout:

```
panel_coco/
  train2017/
  val2017/
  test2017/
  annotations/instances_train2017.json
  annotations/instances_val2017.json
  annotations/instances_test2017.json
```

Zip the **contents** so the Kaggle dataset root contains `train2017`,
`val2017`, and `annotations`:

```powershell
Compress-Archive -Path E:\datasets\panel_coco\* `
  -DestinationPath E:\datasets\panel_coco.zip
```

## 3. Upload the dataset

1. Kaggle → **Datasets → New Dataset**.
2. Upload `panel_coco.zip`.
3. Name it `anime-panel-coco`; keep it **Private**.
4. Create.
5. In the notebook, add the dataset via **Add Input**.

Alternatively, with the Kaggle CLI:

```powershell
pip install kaggle
# Put kaggle.json in C:\Users\<you>\.kaggle\kaggle.json
kaggle datasets create -p E:\datasets\panel_coco
```

Do not commit `kaggle.json`.

## 4. Notebook setup — run these in Kaggle

Do not paste the `venv\Scripts\python.exe` command here. These cells run Linux
shell commands with `!`.

```python
!nvidia-smi
!git clone https://github.com/Megvii-BaseDetection/YOLOX.git
%cd YOLOX
!pip install -q -r requirements.txt
!pip install -q pycocotools onnx onnxsim onnxruntime-gpu
```

Download the YOLOX-Tiny pretrained checkpoint:

```python
!wget -q https://github.com/Megvii-BaseDetection/YOLOX/releases/download/0.1.1rc0/yolox_tiny.pth
```

## 5. Custom experiment

Create `exps/example/custom/panel_tiny.py`:

```python
import os
from yolox.exp import Exp as MyExp


class Exp(MyExp):
    def __init__(self):
        super().__init__()
        self.depth = 0.33
        self.width = 0.375
        self.exp_name = "panel_tiny"
        self.data_dir = "/kaggle/working/panel_coco"
        self.train_ann = "instances_train2017.json"
        self.val_ann = "instances_val2017.json"
        self.num_classes = 1
        self.input_size = (640, 640)
        self.test_size = (640, 640)
        self.max_epoch = 100
        self.eval_interval = 5
        self.data_num_workers = 2
```

Copy the attached dataset into writable storage. If you uploaded the zip:

```python
!mkdir -p /kaggle/working/panel_coco
!unzip -q /kaggle/input/anime-panel-coco/panel_coco.zip -d /kaggle/working/panel_coco
!find /kaggle/working/panel_coco -maxdepth 2 -type d
```

If the dataset was already extracted, use:

```python
!mkdir -p /kaggle/working/panel_coco
!cp -r /kaggle/input/anime-panel-coco/* /kaggle/working/panel_coco/
```

Check that these paths exist before training:

```python
!ls /kaggle/working/panel_coco/train2017 | head
!ls /kaggle/working/panel_coco/annotations
```

## 6. Train

```python
!python tools/train.py -f exps/example/custom/panel_tiny.py \
  -d 1 -b 8 --fp16 -o -c yolox_tiny.pth
```

Start with 100 epochs. Reduce the batch size if the GPU runs out of memory.
Do not train from scratch; always start from `yolox_tiny.pth`.

## 7. Export ONNX

```python
!python tools/export_onnx.py \
  -f exps/example/custom/panel_tiny.py \
  -c YOLOX_outputs/panel_tiny/best_ckpt.pth \
  --output-name panel_yolox_tiny.onnx \
  --decode_in_inference
```

Download `panel_yolox_tiny.onnx` from the notebook output.

## 8. Test locally

Copy the ONNX file to the app's `models/` directory, then in Settings:

- Backend: **YOLOX ONNX (learned)**
- Model path: `models/panel_yolox_tiny.onnx`

Evaluate on the held-out comics before using it in production.

## Notes

- Kaggle sessions are time-limited. Save the notebook, commit it, and download
  weights before the session ends.
- The free GPU is adequate for YOLOX-Tiny, not for SAM2 training.
- Keep the Kaggle dataset private.
- Do not upload copyrighted pages to a **public** dataset.
