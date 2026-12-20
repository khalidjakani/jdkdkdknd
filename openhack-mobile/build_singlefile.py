"""
بناء تطبيق من ملف واحد: OpenHack-App.html

يدمج (index.html + style.css + app.js + data.json + الأيقونة) في ملف HTML
واحد يعمل مباشرة في أي متصفح هاتف — بدون خادم، بدون إنترنت، بدون تثبيت.

التشغيل: python build_singlefile.py
"""

from __future__ import annotations

import base64
from pathlib import Path

BASE = Path(__file__).resolve().parent
STATIC = BASE / "static"
OUT = BASE / "OpenHack-App.html"


def safe(script: str) -> str:
    """منع إغلاق الوسوم النصية داخل JavaScript/JSON المضمّن."""
    return script.replace("</script", "<\\/script")


def main() -> None:
    html = (STATIC / "index.html").read_text(encoding="utf-8")
    css = (STATIC / "style.css").read_text(encoding="utf-8")
    js = (STATIC / "app.js").read_text(encoding="utf-8")
    data = (STATIC / "data.json").read_text(encoding="utf-8")
    icon_b64 = base64.b64encode(
        (STATIC / "icons" / "icon-192.png").read_bytes()
    ).decode()

    # 1) ورقة الأنماط → مضمّنة
    html = html.replace(
        '<link rel="stylesheet" href="./style.css" />',
        f"<style>\n{css}\n</style>",
    )
    # 2) السكربت + بيانات مضمّنة
    html = html.replace(
        '<script src="./app.js"></script>',
        f"<script>window.__EMBEDDED_DATA = {safe(data)};</script>\n"
        f"<script>\n{safe(js)}\n</script>",
    )
    # 3) الأيقونات → data URI (تعمل من file://)
    html = html.replace(
        "./icons/icon-192.png", f"data:image/png;base64,{icon_b64}"
    )
    # 4) manifest/service worker لا يعملان من ملف محلي — نُبقي التسجيل صامتاً
    html = html.replace('<link rel="manifest" href="./manifest.webmanifest" />', "")

    OUT.write_text(html, encoding="utf-8")
    size = OUT.stat().st_size / 1024
    print(f"✅ {OUT.name} — {size:.0f} KB")


if __name__ == "__main__":
    main()
