"""A small vector PDF writer for ezdxf's drawing add-on. Pure Python, no extra packages.

Used for the PDF drawing set both in the local app and in the browser (Pyodide
has no PyMuPDF, and PyMuPDF is AGPL). It records what ezdxf's Frontend draws,
places it on the page the same way ezdxf's PyMuPDF backend does, and writes
lines, curves and filled shapes (text arrives as filled outlines) straight into
PDF page content. Images are embedded as RGB with an alpha mask.

    pdf = PdfDocument(title="E_sheets")
    backend = PdfBackend()
    Frontend(RenderContext(doc), backend, config=cfg).draw_layout(doc.modelspace())
    backend.add_page_to(pdf, page, settings=..., render_box=...)
    data = pdf.tobytes()
"""
from __future__ import annotations

import copy
import zlib
from typing import Iterable

from ezdxf.addons.drawing import layout, recorder
from ezdxf.addons.drawing.backend import BackendInterface, BkPath2d, BkPoints2d, ImageData
from ezdxf.addons.drawing.config import Configuration, LineweightPolicy
from ezdxf.addons.drawing.properties import BackendProperties
from ezdxf.colors import RGB
from ezdxf.math import BoundingBox2d, Vec2
from ezdxf.path import Command

MM_TO_PT = 72.0 / 25.4


def _n(v: float) -> str:
    """A number for the content stream, short and without exponents."""
    s = f"{v:.3f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


class PdfDocument:
    """Pages of vector content, written out as one PDF file."""

    def __init__(self, title: str = "", creator: str = "ElecCAD") -> None:
        self.title = title
        self.creator = creator
        self.pages: list[dict] = []     # {w, h, content, images, gstates}

    def add_page(self, width_pt: float, height_pt: float, content: bytes,
                 images: list[tuple[int, int, bytes, bytes]] | None = None,
                 gstates: dict[str, float] | None = None) -> None:
        self.pages.append({"w": width_pt, "h": height_pt, "content": content,
                           "images": images or [], "gstates": gstates or {}})

    def tobytes(self) -> bytes:
        objs: list[bytes | None] = [None, None]        # 1 catalog, 2 page tree

        def add(body: bytes) -> int:
            objs.append(body)
            return len(objs)

        def stream(head: str, data: bytes) -> bytes:
            data = zlib.compress(data, 6)
            return (f"<< {head} /Filter /FlateDecode /Length {len(data)} >>\nstream\n".encode()
                    + data + b"\nendstream")

        kids = []
        for pg in self.pages:
            res = []
            if pg["images"]:
                names = []
                for k, (w, h, rgb, alpha) in enumerate(pg["images"]):
                    smask = add(stream(f"/Type /XObject /Subtype /Image /Width {w} /Height {h} "
                                       "/ColorSpace /DeviceGray /BitsPerComponent 8", alpha))
                    img = add(stream(f"/Type /XObject /Subtype /Image /Width {w} /Height {h} "
                                     f"/ColorSpace /DeviceRGB /BitsPerComponent 8 /SMask {smask} 0 R",
                                     rgb))
                    names.append(f"/Im{k} {img} 0 R")
                res.append("/XObject << " + " ".join(names) + " >>")
            if pg["gstates"]:
                gs = " ".join(f"/{name} << /CA {_n(a)} /ca {_n(a)} >>" for name, a in pg["gstates"].items())
                res.append(f"/ExtGState << {gs} >>")
            content = add(stream("", pg["content"]))
            page = add(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {_n(pg['w'])} {_n(pg['h'])}] "
                       f"/Resources << {' '.join(res)} >> /Contents {content} 0 R >>".encode())
            kids.append(page)
        objs[0] = b"<< /Type /Catalog /Pages 2 0 R >>"
        objs[1] = (f"<< /Type /Pages /Count {len(kids)} /Kids [" +
                   " ".join(f"{k} 0 R" for k in kids) + "] >>").encode()
        info = add(f"<< /Title {_pdf_text(self.title)} /Creator {_pdf_text(self.creator)} "
                   f"/Producer {_pdf_text('ElecCAD PDF writer')} >>".encode())

        out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
        offsets = []
        for i, body in enumerate(objs, 1):
            offsets.append(len(out))
            out += f"{i} 0 obj\n".encode() + body + b"\nendobj\n"
        xref = len(out)
        out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
        out += b"".join(f"{o:010d} 00000 n \n".encode() for o in offsets)
        out += (f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R /Info {info} 0 R >>\n"
                f"startxref\n{xref}\n%%EOF\n").encode()
        return bytes(out)


def _pdf_text(s: str) -> str:
    s = "".join(c if 32 <= ord(c) < 127 else "?" for c in s)
    return "(" + s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)") + ")"


class PdfBackend(recorder.Recorder):
    """Records the Frontend's output; add_page_to() lays it out on a page."""

    def add_page_to(self, pdf: PdfDocument, page: layout.Page, *,
                    settings: layout.Settings = layout.Settings(),
                    render_box: BoundingBox2d | None = None) -> None:
        # Same placement as ezdxf's PyMuPDF backend: page origin top left, units pt.
        player = self.player()
        if render_box is None:
            render_box = player.bbox()
        output_layout = layout.Layout(render_box, flip_y=True)
        page = output_layout.get_final_page(page, settings)
        settings = copy.copy(settings)
        w_pt, h_pt = page.width_in_mm * MM_TO_PT, page.height_in_mm * MM_TO_PT
        settings.output_coordinate_space = max(int(w_pt), int(h_pt))
        m = output_layout.get_placement_matrix(page, settings=settings, top_origin=True)
        player.transform(m)
        if settings.crop_at_margins:
            p1, p2 = page.get_margin_rect(top_origin=True)
            k = settings.page_output_scale_factor(page)
            player.crop_rect(p1 * k, p2 * k, 0.1 * MM_TO_PT)
        out = _PdfRender(w_pt, h_pt, settings)
        player.replay(out)
        pdf.add_page(w_pt, h_pt, out.content(), out.images, out.gstates)


class _PdfRender(BackendInterface):
    """Writes the replayed drawing into one page's content stream."""

    def __init__(self, w_pt: float, h_pt: float, settings: layout.Settings) -> None:
        self.w, self.h = w_pt, h_pt
        # flip y: the drawing comes in with the origin top left, y down
        self.ops: list[str] = [f"1 0 0 -1 0 {_n(h_pt)} cm", "1 J 1 j"]
        self.images: list[tuple[int, int, bytes, bytes]] = []
        self.gstates: dict[str, float] = {}
        self.min_lineweight = 0.05
        self.lineweight_scaling = 1.0
        self.lineweight_policy = LineweightPolicy.ABSOLUTE
        space = settings.output_coordinate_space
        self.max_stroke = max(0.1, int(space * settings.max_stroke_width))
        self.min_stroke = max(0.1, int(self.max_stroke * settings.min_stroke_width))
        self._stroke = self._fill = self._width = self._alpha = None

    def content(self) -> bytes:
        return "\n".join(self.ops).encode("ascii")

    # --- state ---
    def _rgb(self, color: str) -> str:
        r, g, b = RGB.from_hex(color[:7]).to_floats()
        return f"{_n(r)} {_n(g)} {_n(b)}"

    def _set_alpha(self, color: str) -> None:
        a = 1.0
        if len(color) >= 9:
            try:
                a = round(int(color[7:9], 16) / 255, 3)
            except ValueError:
                pass
        if a == self._alpha:
            return
        self._alpha = a
        name = f"GS{int(a * 1000)}"
        self.gstates[name] = a
        self.ops.append(f"/{name} gs")

    def _set_stroke(self, p: BackendProperties) -> None:
        self._set_alpha(p.color)
        c = self._rgb(p.color)
        if c != self._stroke:
            self._stroke = c
            self.ops.append(c + " RG")
        w = self._stroke_width(p.lineweight)
        if w != self._width:
            self._width = w
            self.ops.append(_n(w) + " w")

    def _set_fill(self, p: BackendProperties) -> None:
        self._set_alpha(p.color)
        c = self._rgb(p.color)
        if c != self._fill:
            self._fill = c
            self.ops.append(c + " rg")

    def _stroke_width(self, lw: float) -> float:
        if self.lineweight_policy == LineweightPolicy.ABSOLUTE:
            w = max(self.min_lineweight, lw) * MM_TO_PT * self.lineweight_scaling
        elif self.lineweight_policy == LineweightPolicy.RELATIVE:
            lw = max(min(lw, 2.11), 0.05) - 0.05
            w = self.min_stroke + round(lw * (self.max_stroke - self.min_stroke) / 2.06, 1)
        else:
            w = self.min_stroke
        return max(0.1, w)

    # --- geometry ---
    def _path_ops(self, path: BkPath2d, close: bool) -> None:
        ops = self.ops
        start = path.start
        ops.append(f"{_n(start.x)} {_n(start.y)} m")
        for cmd in path.commands():
            e = cmd.end
            if cmd.type == Command.MOVE_TO:
                if close:
                    ops.append("h")
                ops.append(f"{_n(e.x)} {_n(e.y)} m")
            elif cmd.type == Command.LINE_TO:
                ops.append(f"{_n(e.x)} {_n(e.y)} l")
            elif cmd.type == Command.CURVE3_TO:     # quadratic -> cubic
                c = cmd.ctrl
                c1 = start + (c - start) * (2 / 3)
                c2 = e + (c - e) * (2 / 3)
                ops.append(f"{_n(c1.x)} {_n(c1.y)} {_n(c2.x)} {_n(c2.y)} {_n(e.x)} {_n(e.y)} c")
            elif cmd.type == Command.CURVE4_TO:
                a, b = cmd.ctrl1, cmd.ctrl2
                ops.append(f"{_n(a.x)} {_n(a.y)} {_n(b.x)} {_n(b.y)} {_n(e.x)} {_n(e.y)} c")
            start = e
        if close:
            ops.append("h")

    def draw_point(self, pos: Vec2, properties: BackendProperties) -> None:
        self.draw_line(pos, pos, properties)

    def draw_line(self, start: Vec2, end: Vec2, properties: BackendProperties) -> None:
        self._set_stroke(properties)
        self.ops.append(f"{_n(start.x)} {_n(start.y)} m {_n(end.x)} {_n(end.y)} l S")

    def draw_solid_lines(self, lines: Iterable[tuple[Vec2, Vec2]],
                         properties: BackendProperties) -> None:
        self._set_stroke(properties)
        segs = [f"{_n(a.x)} {_n(a.y)} m {_n(b.x)} {_n(b.y)} l" for a, b in lines]
        if segs:
            self.ops.append(" ".join(segs) + " S")

    def draw_path(self, path: BkPath2d, properties: BackendProperties) -> None:
        if len(path) == 0:
            return
        self._set_stroke(properties)
        self._path_ops(path, close=False)
        self.ops.append("S")

    def draw_filled_paths(self, paths: Iterable[BkPath2d], properties: BackendProperties) -> None:
        any_path = False
        for p in paths:
            if not any_path:
                self._set_fill(properties)
                any_path = True
            self._path_ops(p, close=True)
        if any_path:
            self.ops.append("f*")

    def draw_filled_polygon(self, points: BkPoints2d, properties: BackendProperties) -> None:
        v = [Vec2(p) for p in points.to_list()]
        if len(v) < 3:
            return
        self._set_fill(properties)
        self.ops.append(" ".join([f"{_n(v[0].x)} {_n(v[0].y)} m"] +
                                 [f"{_n(p.x)} {_n(p.y)} l" for p in v[1:]]) + " h f*")

    def draw_image(self, image_data: ImageData, properties: BackendProperties) -> None:
        img = image_data.image            # numpy (h, w, 4) RGBA, row 0 at the top
        h, w, _ = img.shape
        t = image_data.transform          # pixel (x right, y down) -> page
        o = t.transform(Vec2(0, h))       # the image's bottom-left pixel corner
        ux = t.transform(Vec2(w, h)) - o  # where the image's unit square's x axis goes
        uy = t.transform(Vec2(0, 0)) - o  # ... and its y axis (to the top row)
        self.images.append((w, h, img[:, :, :3].tobytes(), img[:, :, 3].tobytes()))
        self.ops.append(f"q {_n(ux.x)} {_n(ux.y)} {_n(uy.x)} {_n(uy.y)} {_n(o.x)} {_n(o.y)} cm "
                        f"/Im{len(self.images) - 1} Do Q")

    # --- BackendInterface housekeeping ---
    def configure(self, config: Configuration) -> None:
        self.lineweight_policy = config.lineweight_policy
        if config.min_lineweight:
            self.min_lineweight = max(0.05, config.min_lineweight * 25.4 / 300)
        self.lineweight_scaling = config.lineweight_scaling

    def set_background(self, color: str) -> None:
        if color[:7].lower() in ("#ffffff",) or color[7:9] == "00":
            return
        self._set_fill(BackendProperties(color=color))
        self.ops.append(f"0 0 {_n(self.w)} {_n(self.h)} re f")

    def clear(self) -> None:
        pass

    def finalize(self) -> None:
        pass

    def enter_entity(self, entity, properties) -> None:
        pass

    def exit_entity(self, entity) -> None:
        pass
