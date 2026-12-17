"""PDF drawing set: every sheet as one 11x17 page, true 1:1 scale.

Black and white by default, the way schematics are usually printed, or in
color (on a white page; white wires and text print black). Uses ezdxf's
drawing add-on with PyMuPDF:

    python -m pip install pymupdf
"""
from __future__ import annotations

from pathlib import Path

PDF_HELP = ("Making PDFs needs the PyMuPDF package. Install it with:\n"
            "    python -m pip install pymupdf\n"
            "then restart ElecCAD.")


def pdf_problem() -> str | None:
    """Why PDFs can't be made on this PC, or None if they can."""
    try:
        import pymupdf  # noqa: F401
        import PIL  # noqa: F401  (ezdxf's drawing add-on imports it)
        from ezdxf.addons.drawing import pymupdf as _  # noqa: F401
    except ImportError as exc:
        name = str(exc)
        if "PIL" in name:
            return PDF_HELP.replace("PyMuPDF package", "PyMuPDF and Pillow packages") \
                           .replace("install pymupdf", "install pymupdf pillow")
        return PDF_HELP
    return None


def _page(dxf_path: Path, color: bool, size_in: tuple[float, float]) -> bytes:
    import ezdxf
    from ezdxf.addons.drawing import Frontend, RenderContext, layout
    from ezdxf.addons.drawing import pymupdf as pm
    from ezdxf.addons.drawing.config import BackgroundPolicy, ColorPolicy, Configuration

    from ezdxf.math import BoundingBox2d
    from .render import page_fit, paper_size

    doc = ezdxf.readfile(dxf_path)
    backend = pm.PyMuPdfBackend()
    cfg = Configuration(background_policy=BackgroundPolicy.WHITE,
                        color_policy=ColorPolicy.COLOR if color else ColorPolicy.BLACK)
    Frontend(RenderContext(doc), backend, config=cfg).draw_layout(doc.modelspace())
    page = layout.Page(size_in[0], size_in[1], layout.Units.inch,
                       margins=layout.Margins.all(0))
    # Drawings are in inches and the page works in mm: 25.4 = true 1:1. A sheet
    # bigger than the page (your own larger title block) is scaled to fit, centred.
    paper = paper_size(doc)
    k = page_fit(paper)[2]
    return backend.get_pdf_bytes(page, settings=layout.Settings(fit_page=False, scale=25.4 * k),
                                 render_box=BoundingBox2d([(0, 0), paper]))


def write_pdf(dxf_paths: list[Path], out_path: Path, color: bool = False,
              size_in: tuple[float, float] = (17.0, 11.0)) -> Path:
    """Combine the sheets into one PDF, in the order given."""
    problem = pdf_problem()
    if problem:
        raise RuntimeError(problem)
    import pymupdf

    out = pymupdf.open()
    for path in dxf_paths:
        with pymupdf.open("pdf", _page(Path(path), color, size_in)) as one:
            out.insert_pdf(one)
    out.set_metadata({"title": Path(out_path).stem, "creator": "ElecCAD"})
    out.save(out_path, garbage=3, deflate=True)
    out.close()
    return Path(out_path)
