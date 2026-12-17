"""Draw a sheet as SVG, for on-screen previews and for printing.

Used by the local app (app.py) and the online version (webapi.py).

    screen       black background, AutoCAD colors - the preview
    print_bw     white page, all black, 11x17 at true 1:1 scale
    print_color  white page, AutoCAD colors (white prints black), 11x17 at 1:1
"""
from __future__ import annotations

from pathlib import Path

PAGE_IN = (17.0, 11.0)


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
    page = layout.Page(PAGE_IN[0], PAGE_IN[1], layout.Units.inch, margins=layout.Margins.all(0))
    # Drawings are in inches and the page works in mm: 25.4 = true 1:1.
    # The paper (0,0)-(17,11) fills the page exactly, whatever is drawn, so a
    # point on the drawing is always at the same place on the page (hotspots.py
    # relies on this to put clickable boxes over the preview).
    paper = BoundingBox2d([(0, 0), PAGE_IN])
    return backend.get_string(page, settings=layout.Settings(fit_page=False, scale=25.4),
                              render_box=paper)
