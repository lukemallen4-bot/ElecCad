"""Build the online version of ElecCAD into _site/ (published by GitHub Pages).

    python scripts/build_site.py            # downloads the ezdxf wheel with pip
    python scripts/build_site.py --wheel-dir DIR   # use an ezdxf wheel already in DIR
    python scripts/build_site.py --channel dev --out _site/dev   # the development copy

The published site has two copies (see .github/workflows/pages.yml):
  - the review copy at the site root, frozen at the git tag named in REVIEW_VERSION,
    so people trying ElecCAD see a version that doesn't change under them
  - the development copy at /dev/, rebuilt from main on every push
--channel marks which one a build is (a DEV badge, and its own automatic copy).

The site is the same page as the local app (elecad/web) plus browser.js,
which runs the ElecCAD Python code in the browser with Pyodide. It needs:
  - the elecad package, zipped
  - the pure-Python ezdxf wheel (its other dependencies come from Pyodide's CDN)
  - a font for drawing sheet text (DejaVu Sans, free to redistribute)
File names carry a content hash, so browsers never use a stale copy.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "_site"     # --out changes it
EZDXF_VERSION = "1.4.5"


def short_hash(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()[:10]


def put(name: str, data: bytes, hashed: bool = True) -> str:
    """Write a file into the site, with a content hash in its name."""
    if hashed:
        stem, dot, ext = name.rpartition(".")
        name = f"{stem}-{short_hash(data)}.{ext}"
    (OUT / name).parent.mkdir(parents=True, exist_ok=True)
    (OUT / name).write_bytes(data)
    return name


def code_zip() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted((ROOT / "elecad").glob("*.py")):
            # fixed timestamp, so the zip (and its hash) only changes with the code
            z.writestr(zipfile.ZipInfo(f"elecad/{f.name}", (2020, 1, 1, 0, 0, 0)), f.read_bytes())
        for f in sorted((ROOT / "elecad" / "templates").glob("*.dxf")):
            # the built-in title block (titleblock.DEFAULT_FILE)
            z.writestr(zipfile.ZipInfo(f"elecad/templates/{f.name}", (2020, 1, 1, 0, 0, 0)),
                       f.read_bytes())
    return buf.getvalue()


def ezdxf_wheel(wheel_dir: Path | None) -> Path:
    name = f"ezdxf-{EZDXF_VERSION}-py3-none-any.whl"
    if wheel_dir and (wheel_dir / name).exists():
        return wheel_dir / name
    tmp = ROOT / "_build"
    tmp.mkdir(exist_ok=True)
    subprocess.run([sys.executable, "-m", "pip", "download", f"ezdxf=={EZDXF_VERSION}",
                    "--no-deps", "--only-binary=:all:", "--platform", "any",
                    "--python-version", "3.14", "-d", str(tmp), "-q"], check=True)
    return tmp / name


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--wheel-dir", type=Path)
    ap.add_argument("--out", type=Path, help="output folder (default _site)")
    ap.add_argument("--channel", choices=["review", "dev"], default="",
                    help="which published copy this is")
    args = ap.parse_args()
    global OUT
    if args.out:
        OUT = args.out.resolve()

    shutil.rmtree(OUT, ignore_errors=True)
    OUT.mkdir(parents=True)
    web = ROOT / "elecad" / "web"

    wheel = ezdxf_wheel(args.wheel_dir)
    assets = {
        # Pyodide installs a wheel only under its real file name, so it isn't hashed.
        "ezdxf": put(f"wheels/{wheel.name}", wheel.read_bytes(), hashed=False),
        "code": put("elecad.zip", code_zip()),
        "font": put("fonts/DejaVuSans.ttf", (ROOT / "site/fonts/DejaVuSans.ttf").read_bytes()),
    }
    put("fonts/DejaVu-LICENSE.txt", (ROOT / "site/fonts/DejaVu-LICENSE.txt").read_bytes(), hashed=False)
    js = {n: put(n, (web / n).read_bytes()) for n in ("app.js", "browser.js", "style.css", "logo.svg")}

    html = (web / "index.html").read_text(encoding="utf-8")
    html = html.replace('href="style.css"', f'href="{js["style.css"]}"')
    html = html.replace('src="logo.svg"', f'src="{js["logo.svg"]}"')
    html = html.replace('<script src="app.js"></script>', f'<script src="{js["app.js"]}"></script>')
    html = html.replace("<!--ONLINE-->",
                        f"<script>window.ELECCAD_ASSETS = {json.dumps(assets)};"
                        f" window.ELECCAD_CHANNEL = {json.dumps(args.channel)};</script>\n"
                        f'<script src="{js["browser.js"]}"></script>')
    (OUT / "index.html").write_text(html, encoding="utf-8")
    shutil.copy(ROOT / "examples" / "sample_project.eccad.json", OUT / "sample_project.eccad.json")
    (OUT / ".nojekyll").write_text("")   # serve files as-is
    print("built", OUT)
    for f in sorted(OUT.rglob("*")):
        if f.is_file():
            print(f"  {f.relative_to(OUT)}  {f.stat().st_size // 1024} KB")


if __name__ == "__main__":
    main()
