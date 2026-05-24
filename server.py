import json
import mimetypes
import os
import sys
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from zoom_cls_map import draw_zoom_panel, load_roi, save_roi  # noqa: E402


HOST = "127.0.0.1"
PORT = 8765
STATIC_DIR = ROOT / "static"


def read_json(handler):
    length = int(handler.headers.get("Content-Length", "0"))
    raw = handler.rfile.read(length)
    return json.loads(raw.decode("utf-8"))


def write_json(handler, data, status=200):
    payload = json.dumps(data, ensure_ascii=False).encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Content-Length", str(len(payload)))
    handler.end_headers()
    handler.wfile.write(payload)


def normalize_path(value):
    return Path(value).expanduser().resolve()


def pick_path(kind):
    import tkinter as tk
    from tkinter import filedialog

    root = tk.Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    if kind == "file":
        value = filedialog.askopenfilename(
            title="选择图片",
            filetypes=[
                ("Image files", "*.png *.jpg *.jpeg *.tif *.tiff *.bmp"),
                ("All files", "*.*"),
            ],
        )
    elif kind == "dir":
        value = filedialog.askdirectory(title="选择文件夹")
    else:
        value = ""
    root.destroy()
    return value


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        print("%s - %s" % (self.address_string(), fmt % args))

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path == "/":
            return self.serve_static("index.html")
        if parsed.path.startswith("/static/"):
            return self.serve_static(parsed.path.removeprefix("/static/"))
        if parsed.path == "/api/image":
            return self.serve_image(parsed)
        if parsed.path == "/api/list":
            return self.list_images(parsed)
        write_json(self, {"error": "Not found"}, 404)

    def do_POST(self):
        try:
            if self.path == "/api/save-roi":
                return self.save_roi()
            if self.path == "/api/apply":
                return self.apply_roi()
            if self.path == "/api/pick-file":
                return write_json(self, {"path": pick_path("file")})
            if self.path == "/api/pick-dir":
                return write_json(self, {"path": pick_path("dir")})
            write_json(self, {"error": "Not found"}, 404)
        except Exception as exc:
            write_json(self, {"error": str(exc)}, 500)

    def serve_static(self, rel):
        path = (STATIC_DIR / rel).resolve()
        if not str(path).startswith(str(STATIC_DIR.resolve())) or not path.is_file():
            return write_json(self, {"error": "Static file not found"}, 404)
        content = path.read_bytes()
        mime = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        self.send_response(200)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def serve_image(self, parsed):
        query = urllib.parse.parse_qs(parsed.query)
        image_path = normalize_path(query.get("path", [""])[0])
        if not image_path.is_file():
            return write_json(self, {"error": f"Image not found: {image_path}"}, 404)
        content = image_path.read_bytes()
        mime = mimetypes.guess_type(image_path.name)[0] or "image/png"
        self.send_response(200)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def list_images(self, parsed):
        query = urllib.parse.parse_qs(parsed.query)
        folder = normalize_path(query.get("dir", [""])[0])
        if not folder.is_dir():
            return write_json(self, {"error": f"Folder not found: {folder}"}, 404)
        suffixes = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp"}
        images = [
            str(p)
            for p in sorted(folder.iterdir())
            if p.is_file() and p.suffix.lower() in suffixes and not p.stem.endswith("_zoom")
        ]
        write_json(self, {"images": images})

    def save_roi(self):
        data = read_json(self)
        roi_path = normalize_path(data["roiPath"])
        image_path = data.get("imagePath")
        roi = {
            "x": int(round(float(data["x"]))),
            "y": int(round(float(data["y"]))),
            "w": int(round(float(data["w"]))),
            "h": int(round(float(data["h"]))),
        }
        save_roi(roi_path, roi, image_path)
        write_json(self, {"ok": True, "roiPath": str(roi_path), "roi": roi})

    def apply_roi(self):
        data = read_json(self)
        roi_path = normalize_path(data["roiPath"])
        input_dir = normalize_path(data["inputDir"])
        out_dir = normalize_path(data["outDir"])
        border = int(data.get("border", 4))
        gap = int(data.get("gap", 0))
        zoom_height_ratio = float(data.get("zoomHeightRatio", 1.0))
        connectors = bool(data.get("connectors", True))
        scale_roi = bool(data.get("scaleRoi", True))
        zoom_scale_value = data.get("zoomScale")
        zoom_scale = None if zoom_scale_value in ("", None) else float(zoom_scale_value)

        roi = load_roi(roi_path)
        suffixes = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp"}
        images = [
            p
            for p in sorted(input_dir.iterdir())
            if p.is_file() and p.suffix.lower() in suffixes and not p.stem.endswith("_zoom")
        ]
        if not images:
            raise RuntimeError(f"No images found in {input_dir}")

        outputs = []
        for image in images:
            out_path = out_dir / f"{image.stem}_zoom{image.suffix}"
            draw_zoom_panel(
                image,
                out_path,
                roi,
                border=border,
                gap=gap,
                zoom_height_ratio=zoom_height_ratio,
                zoom_scale=zoom_scale,
                connectors=connectors,
                scale_roi=scale_roi,
                resample="nearest",
            )
            outputs.append(str(out_path))
        write_json(self, {"ok": True, "count": len(outputs), "outputs": outputs})


def main():
    os.chdir(ROOT)
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    print(f"Open http://{HOST}:{PORT}")
    server.serve_forever()


if __name__ == "__main__":
    main()
