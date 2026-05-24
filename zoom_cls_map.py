import argparse
import glob
import json
from pathlib import Path

from PIL import Image, ImageDraw


def load_roi(path):
    with open(path, "r", encoding="utf-8") as f:
        roi = json.load(f)
    for key in ("x", "y", "w", "h"):
        if key not in roi:
            raise ValueError(f"ROI file is missing '{key}': {path}")
    loaded = {key: int(round(float(roi[key]))) for key in ("x", "y", "w", "h")}
    if "source_size" in roi and len(roi["source_size"]) == 2:
        loaded["source_size"] = [
            int(round(float(roi["source_size"][0]))),
            int(round(float(roi["source_size"][1]))),
        ]
    return loaded


def save_roi(path, roi, image_path=None):
    data = {key: int(roi[key]) for key in ("x", "y", "w", "h")}
    if image_path:
        with Image.open(image_path) as img:
            data["source_image"] = str(image_path)
            data["source_size"] = [img.width, img.height]
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    print(f"Saved ROI: {path}")


def clamp_roi(roi, image_size):
    img_w, img_h = image_size
    x = max(0, min(int(roi["x"]), img_w - 1))
    y = max(0, min(int(roi["y"]), img_h - 1))
    w = max(1, int(roi["w"]))
    h = max(1, int(roi["h"]))
    if x + w > img_w:
        w = img_w - x
    if y + h > img_h:
        h = img_h - y
    return {"x": x, "y": y, "w": w, "h": h}


def scale_roi_to_image(roi, image_size):
    source_size = roi.get("source_size")
    if not source_size:
        return {key: roi[key] for key in ("x", "y", "w", "h")}

    src_w, src_h = source_size
    img_w, img_h = image_size
    if src_w <= 0 or src_h <= 0:
        return {key: roi[key] for key in ("x", "y", "w", "h")}

    sx = img_w / src_w
    sy = img_h / src_h
    return {
        "x": int(round(roi["x"] * sx)),
        "y": int(round(roi["y"] * sy)),
        "w": int(round(roi["w"] * sx)),
        "h": int(round(roi["h"] * sy)),
    }


def draw_zoom_panel(
    image_path,
    out_path,
    roi,
    border=4,
    gap=0,
    zoom_height_ratio=1.0,
    zoom_scale=None,
    connectors=True,
    scale_roi=True,
    red=(255, 0, 0),
    resample="nearest",
):
    image_path = Path(image_path)
    out_path = Path(out_path)
    img = Image.open(image_path).convert("RGB")
    if scale_roi:
        roi = scale_roi_to_image(roi, img.size)
    roi = clamp_roi(roi, img.size)

    x, y, w, h = roi["x"], roi["y"], roi["w"], roi["h"]
    marked = img.copy()
    draw = ImageDraw.Draw(marked)
    for i in range(border):
        draw.rectangle([x - i, y - i, x + w - 1 + i, y + h - 1 + i], outline=red)
    if connectors:
        line_width = max(1, border)
        draw.line([(x + w - 1, y), (img.width - 1, 0)], fill=red, width=line_width)
        draw.line(
            [(x + w - 1, y + h - 1), (img.width - 1, img.height - 1)],
            fill=red,
            width=line_width,
        )

    crop = img.crop((x, y, x + w, y + h))
    if zoom_scale is not None:
        zoom_w = max(1, int(round(w * zoom_scale)))
        zoom_h = max(1, int(round(h * zoom_scale)))
    else:
        zoom_h = max(1, int(round(img.height * zoom_height_ratio)))
        zoom_w = max(1, int(round(w * zoom_h / h)))

    filter_map = {
        "nearest": Image.Resampling.NEAREST,
        "bilinear": Image.Resampling.BILINEAR,
        "bicubic": Image.Resampling.BICUBIC,
    }
    crop = crop.resize((zoom_w, zoom_h), filter_map[resample])

    crop_marked = crop.copy()
    draw = ImageDraw.Draw(crop_marked)
    for i in range(border):
        draw.rectangle([i, i, zoom_w - 1 - i, zoom_h - 1 - i], outline=red)

    canvas_w = img.width + gap + zoom_w
    canvas_h = max(img.height, zoom_h)
    canvas = Image.new("RGB", (canvas_w, canvas_h), (255, 255, 255))
    canvas.paste(marked, (0, 0))
    canvas.paste(crop_marked, (img.width + gap, 0))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_path)
    print(f"Saved: {out_path}")


def select_roi_interactive(image_path, roi_path):
    import tkinter as tk
    from PIL import ImageTk

    img = Image.open(image_path).convert("RGB")
    max_w, max_h = 1200, 800
    scale = min(max_w / img.width, max_h / img.height, 1.0)
    shown_size = (int(round(img.width * scale)), int(round(img.height * scale)))
    shown = img.resize(shown_size, Image.Resampling.NEAREST)

    root = tk.Tk()
    root.title("Drag ROI, press Enter to save")
    photo = ImageTk.PhotoImage(shown)
    canvas = tk.Canvas(root, width=shown.width, height=shown.height, cursor="crosshair")
    canvas.pack()
    canvas.create_image(0, 0, anchor="nw", image=photo)

    state = {"start": None, "rect": None, "roi": None}

    def to_original(v):
        return int(round(v / scale))

    def on_press(event):
        state["start"] = (event.x, event.y)
        if state["rect"] is not None:
            canvas.delete(state["rect"])
        state["rect"] = canvas.create_rectangle(
            event.x, event.y, event.x, event.y, outline="red", width=2
        )

    def on_drag(event):
        if state["start"] is None or state["rect"] is None:
            return
        x0, y0 = state["start"]
        canvas.coords(state["rect"], x0, y0, event.x, event.y)

    def on_release(event):
        if state["start"] is None:
            return
        x0, y0 = state["start"]
        x1, y1 = event.x, event.y
        left, right = sorted((max(0, x0), min(shown.width - 1, x1)))
        top, bottom = sorted((max(0, y0), min(shown.height - 1, y1)))
        state["roi"] = {
            "x": to_original(left),
            "y": to_original(top),
            "w": max(1, to_original(right - left)),
            "h": max(1, to_original(bottom - top)),
        }

    def on_enter(_event=None):
        root.destroy()

    canvas.bind("<ButtonPress-1>", on_press)
    canvas.bind("<B1-Motion>", on_drag)
    canvas.bind("<ButtonRelease-1>", on_release)
    root.bind("<Return>", on_enter)
    root.bind("<Escape>", on_enter)
    root.mainloop()

    if not state["roi"]:
        raise RuntimeError("No ROI was selected.")
    save_roi(roi_path, clamp_roi(state["roi"], img.size), image_path)


def collect_images(args):
    images = []
    for image in args.images or []:
        images.append(Path(image))
    if args.input_dir:
        input_dir = Path(args.input_dir)
        for pattern in args.patterns:
            images.extend(Path(p) for p in glob.glob(str(input_dir / pattern)))
    seen = set()
    unique = []
    for image in images:
        resolved = str(image.resolve())
        if resolved in seen or image.name.lower().endswith("_zoom.png"):
            continue
        seen.add(resolved)
        unique.append(image)
    return unique


def main():
    parser = argparse.ArgumentParser(
        description="Create classification-map zoom panels with a shared red ROI."
    )
    subparsers = parser.add_subparsers(dest="cmd", required=True)

    p_select = subparsers.add_parser("select", help="Interactively select an ROI.")
    p_select.add_argument("--image", required=True)
    p_select.add_argument("--roi", required=True)

    p_manual = subparsers.add_parser("manual", help="Save an ROI from numeric values.")
    p_manual.add_argument("--roi", required=True)
    p_manual.add_argument("--image")
    p_manual.add_argument("--x", required=True, type=int)
    p_manual.add_argument("--y", required=True, type=int)
    p_manual.add_argument("--w", required=True, type=int)
    p_manual.add_argument("--h", required=True, type=int)

    p_apply = subparsers.add_parser("apply", help="Apply a saved ROI to images.")
    p_apply.add_argument("--roi", required=True)
    p_apply.add_argument("--images", nargs="*")
    p_apply.add_argument("--input-dir")
    p_apply.add_argument("--patterns", nargs="+", default=["*.png", "*.jpg", "*.jpeg"])
    p_apply.add_argument("--out-dir", required=True)
    p_apply.add_argument("--suffix", default="_zoom")
    p_apply.add_argument("--border", type=int, default=4)
    p_apply.add_argument("--gap", type=int, default=0)
    p_apply.add_argument("--zoom-height-ratio", type=float, default=1.0)
    p_apply.add_argument("--zoom-scale", type=float)
    p_apply.add_argument(
        "--no-connectors",
        action="store_true",
        help="Do not draw lines from the ROI to the original image corners.",
    )
    p_apply.add_argument(
        "--no-scale-roi",
        action="store_true",
        help="Do not scale ROI coordinates when image sizes differ from the ROI source image.",
    )
    p_apply.add_argument(
        "--resample", choices=["nearest", "bilinear", "bicubic"], default="nearest"
    )

    args = parser.parse_args()

    if args.cmd == "select":
        select_roi_interactive(args.image, args.roi)
    elif args.cmd == "manual":
        roi = {"x": args.x, "y": args.y, "w": args.w, "h": args.h}
        if args.image:
            with Image.open(args.image) as img:
                roi = clamp_roi(roi, img.size)
        save_roi(args.roi, roi, args.image)
    elif args.cmd == "apply":
        roi = load_roi(args.roi)
        images = collect_images(args)
        if not images:
            raise RuntimeError("No input images found.")
        out_dir = Path(args.out_dir)
        for image in images:
            out_path = out_dir / f"{image.stem}{args.suffix}{image.suffix}"
            draw_zoom_panel(
                image,
                out_path,
                roi,
                border=args.border,
                gap=args.gap,
                zoom_height_ratio=args.zoom_height_ratio,
                zoom_scale=args.zoom_scale,
                connectors=not args.no_connectors,
                scale_roi=not args.no_scale_roi,
                resample=args.resample,
            )


if __name__ == "__main__":
    main()
