"""Draw a sheet as SVG, for on-screen previews and for printing.

Used by the local app (app.py) and the online version (webapi.py).

    screen       black background, AutoCAD colors - the preview
    print_bw     white page, all black, 11x17 at true 1:1 scale
    print_color  white page, AutoCAD colors (white prints black), 11x17 at 1:1
"""
from __future__ import annotations

from pathlib import Path

PAGE_IN = (17.0, 11.0)


def paper_size(doc) -> tuple[float, float]:
    """The sheet's size in inches, from the drawing limits ElecCAD writes."""
    # Only trust a size ElecCAD wrote itself: new drawings default their
    # limits to A3 in mm (420 x 297), which is not a sheet size here.
    try:
        w, h = (float(v) for v in doc.header.custom_vars.get("ELECCAD_PAPER", "").split("x"))
        if w > 1 and h > 1:
            return w, h
    except (ValueError, AttributeError):
        pass
    return PAGE_IN


def page_fit(paper: tuple[float, float]) -> tuple[float, float, float]:
    """(page width, page height, scale) to show a sheet on 11x17: 1:1 for an
    11x17 sheet, scaled down for a bigger one. Page keeps the sheet's shape."""
    k = min(1.0, PAGE_IN[0] / paper[0], PAGE_IN[1] / paper[1])
    return paper[0] * k, paper[1] * k, k


def render_svg(dxf_path: Path, mode: str = "screen") -> str:
    import ezdxf
    from ezdxf.addons.drawing import Frontend, RenderContext, layout, svg
    from ezdxf.addons.drawing.config import BackgroundPolicy, ColorPolicy, Configuration
    from ezdxf.math import BoundingBox2d

    doc = ezdxf.readfile(dxf_path)
    backend = svg.SVGBackend()
    if mode == "screen":
        cfg = Configuration(background_policy=BackgroundPolicy.BLACK)
    else:
        cfg = Configuration(background_policy=BackgroundPolicy.WHITE,
                            color_policy=(ColorPolicy.COLOR if mode == "print_color"
                                          else ColorPolicy.BLACK))
    Frontend(RenderContext(doc), backend, config=cfg).draw_layout(doc.modelspace())
    size = paper_size(doc)
    pw, ph, k = page_fit(size)
    page = layout.Page(pw, ph, layout.Units.inch, margins=layout.Margins.all(0))
    # Drawings are in inches and the page works in mm: 25.4 = true 1:1.
    # The paper fills the page exactly, whatever is drawn, so a point on the
    # drawing is always at the same place on the page (hotspots.py relies on
    # this to put clickable boxes over the preview).
    paper = BoundingBox2d([(0, 0), size])
    return backend.get_string(page, settings=layout.Settings(fit_page=False, scale=25.4 * k),
                              render_box=paper)
