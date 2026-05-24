# Classification Map ROI Zoom

做对比实验的时候，看到其他论文在展示结果时会把分类结果的局部区域放大，方便读者比较局部细节和模型表现。这个项目就是为了快速生成这种“原图 + 红框局部放大”的分类结果图。

A lightweight local web tool for adding a red ROI box and a side-by-side zoomed crop to remote sensing classification maps.

It is designed for paper figure preparation: select one region on a reference image, save the ROI coordinates, and apply the same ROI to all method result maps in the same dataset folder.

## 效果展示

![Classification map ROI zoom demo](assets/demo.png)

## Features

- Load local image files through the browser UI.
- Select a rectangular ROI by dragging on the canvas.
- Manually edit `x`, `y`, `w`, and `h`.
- Save ROI coordinates as JSON.
- Batch apply one ROI to all images in a folder.
- Automatically scale ROI coordinates when images have different sizes, such as `9536 x 2404` and `4768 x 1202`.
- Control red box and connector line thickness.
- Draw connector lines from the ROI right-top and right-bottom corners to the original image right-top and right-bottom corners.
- Generate output images without overwriting the originals.

## Install

Python 3.9+ is recommended.

```bash
pip install -r requirements.txt
```

`tkinter` is used for native file/folder selection dialogs. It is included with most standard Python installations on Windows.

## Run

On Windows, double-click:

```text
start_windows.bat
```

Or run manually:

```bash
python server.py
```

Then open:

```text
http://127.0.0.1:8765
```

## Workflow

1. Click `选择` beside the image path and choose a classification map.
2. Drag on the image to draw a red ROI box.
3. Adjust `红框/连线粗细` if needed.
4. Keep `不同尺寸图片自动缩放 ROI` enabled when images in the same set have different resolutions.
5. Click `保存 ROI`.
6. Set the input folder and output folder.
7. Click `批量生成`.

The output images are saved with a `_zoom` suffix.

## Command Line

You can also use the core script directly.

Save ROI manually:

```bash
python zoom_cls_map.py manual --roi D:\Desktop\Houston2018_roi.json --image D:\path\to\Houston2018_gt.png --x 100 --y 100 --w 400 --h 200
```

Apply ROI to all images in a folder:

```bash
python zoom_cls_map.py apply --roi D:\Desktop\Houston2018_roi.json --input-dir D:\path\to\Houston2018 --out-dir D:\Desktop\Houston2018_zoom --border 8 --gap 0 --zoom-height-ratio 1.0
```

Disable automatic ROI scaling:

```bash
python zoom_cls_map.py apply --roi D:\Desktop\Houston2018_roi.json --input-dir D:\path\to\Houston2018 --out-dir D:\Desktop\Houston2018_zoom --no-scale-roi
```

Disable connector lines:

```bash
python zoom_cls_map.py apply --roi D:\Desktop\Houston2018_roi.json --input-dir D:\path\to\Houston2018 --out-dir D:\Desktop\Houston2018_zoom --no-connectors
```

## Notes

- Classification maps should generally use nearest-neighbor resizing to avoid mixed colors.
- The generated images are intended for figure visualization. They do not modify classification labels or metrics.
