"""Render meeting/document PDFs with headless Chromium (Playwright).

The page HTML comes from the Jinja2 templates + the body builders. The repeating
header/footer are Chromium print templates: they can't load URLs or the page's
fonts, so they use inline styles and data-URI logos. The page fonts (Latin-subset
WOFF2) are inlined too, so nothing is fetched: the page holds what users wrote,
so it runs without JavaScript and without access to the network.

Chromium comes with the container image; locally, `playwright install chromium`.
Without it `PdfUnavailable` is raised.
"""

import asyncio
import base64
from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader
from playwright.async_api import Error as PlaywrightError
from playwright.async_api import PdfMargins, Route, async_playwright

from app.pdf.html_builders import (
    DOC_TYPE_LABELS,
    build_document_parts,
    build_meeting_body,
    format_date_pt,
)

_DIR = Path(__file__).parent
_env = Environment(loader=FileSystemLoader(str(_DIR / "templates")), autoescape=False)

_LINE1 = "Agrupamento 61 - Santa Maria dos Olivais"
_LINE2 = "Escutismo Católico Português"
_LOCATION = "Olivais"

# Page margins; the top/bottom ones hold the header/footer templates.
_MARGIN: PdfMargins = {"top": "34mm", "bottom": "18mm", "left": "20mm", "right": "20mm"}

# One at a time: a small server doesn't have the memory for many browsers.
_one_at_a_time = asyncio.Semaphore(1)


class PdfUnavailable(RuntimeError):
    """Chromium isn't installed (local dev / tests)."""


def _data_uri(path: Path, mime: str) -> str:
    return f"data:{mime};base64,{base64.b64encode(path.read_bytes()).decode()}"


def _font_face(family: str, filename: str, weight: str = "normal") -> str:
    src = _data_uri(_DIR / "fonts" / filename, "font/woff2")
    return (
        f"@font-face {{ font-family: '{family}'; font-weight: {weight}; "
        f"src: url('{src}') format('woff2'); }}"
    )


# Read once at import (~180 KB).
_FONTS_CSS = "\n".join(
    [
        _font_face("Lato", "Lato-Regular.woff2"),
        _font_face("Lato", "Lato-Bold.woff2", "bold"),
        _font_face("Caveat", "Caveat-Regular.woff2"),
    ]
)
_LEFT_LOGO = _data_uri(_DIR / "assets" / "scouthouse61.jpeg", "image/jpeg")
_RIGHT_LOGO = _data_uri(_DIR / "assets" / "cne.jpeg", "image/jpeg")

# Chromium print templates: font-size must be set explicitly (default is ~0).
_HEADER = f"""<div style="width:100%;margin:0 20mm;font-family:Helvetica,Arial,sans-serif;
-webkit-print-color-adjust:exact;display:flex;align-items:center;justify-content:space-between;">
<img src="{_LEFT_LOGO}" style="width:16mm;height:16mm;object-fit:contain;"/>
<div style="text-align:center;">
<div style="font-size:12pt;font-weight:bold;color:#1e40af;">{_LINE1}</div>
<div style="font-size:8.5pt;color:#555;">{_LINE2}</div>
</div>
<img src="{_RIGHT_LOGO}" style="width:16mm;height:16mm;object-fit:contain;"/>
</div>"""

_FOOTER = """<div style="width:100%;text-align:center;font-family:Helvetica,Arial,sans-serif;
font-size:7pt;color:#666;">CNE - instituição de utilidade pública &nbsp;·&nbsp;
Página <span class="pageNumber"></span> de <span class="totalPages"></span></div>"""


async def _offline(route: Route) -> None:
    await route.abort()


async def _render(html: str) -> bytes:
    async with _one_at_a_time, async_playwright() as pw:
        try:
            chromium = await pw.chromium.launch()
        except PlaywrightError as err:
            if "Executable doesn't exist" in str(err):
                raise PdfUnavailable("Run: playwright install chromium") from err
            raise
        try:
            context = await chromium.new_context(java_script_enabled=False)
            await context.route("**/*", _offline)
            page = await context.new_page()
            await page.set_content(html)
            return await page.pdf(
                format="A4",
                print_background=True,
                display_header_footer=True,
                header_template=_HEADER,
                footer_template=_FOOTER,
                margin=_MARGIN,
            )
        finally:
            await chromium.close()


def meeting_html(meeting: dict[str, Any]) -> str:
    return _env.get_template("meeting.html.j2").render(
        title=f"Ata de Reunião - {meeting.get('identifier', '')}",
        fonts_css=_FONTS_CSS,
        body=build_meeting_body(meeting),
    )


def document_html(doc: dict[str, Any]) -> str:
    body_content, signature_block = build_document_parts(doc)
    return _env.get_template("document.html.j2").render(
        title=doc.get("identifier", ""),
        fonts_css=_FONTS_CSS,
        identifier=doc.get("identifier", ""),
        type_label=DOC_TYPE_LABELS.get(doc.get("type", ""), doc.get("type", "")),
        location=_LOCATION,
        created_at=format_date_pt(doc["createdAt"]),
        body_content=body_content,
        signature_block=signature_block,
    )


async def generate_meeting_pdf(meeting: dict[str, Any]) -> bytes:
    return await _render(meeting_html(meeting))


async def generate_document_pdf(doc: dict[str, Any]) -> bytes:
    return await _render(document_html(doc))
