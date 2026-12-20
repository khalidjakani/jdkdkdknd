"""
OpenHack Mobile — تطبيق جوال لعرض نتائج فحوصات OpenHack.

يعمل كخادم ويب متجاوب مع الهواتف (PWA):
  * يقدّم واجهة الجوال (Arabic RTL) من مجلد static/
  * يمرّر واجهة OpenHack البيانية (/api/*) إلى لوحة التحكم المحلية 127.0.0.1:6969
    مع إعادة كتابة ترويسة Host إلى القيم التي تسمح بها أمان OpenHack
  * يعرض بيانات تجريبية معلّمة عندما لا توجد فحوصات حقيقية بعد (لا يوجد مفتاح API)

تشغيل:
  .venv/bin/uvicorn app:app --host 0.0.0.0 --port 8080
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
UPSTREAM = "http://127.0.0.1:6969"  # OpenHack dashboard (loopback only)
UPSTREAM_HOST = "127.0.0.1:6969"  # Host header accepted by OpenHack's security check

# Headers the browser sends that OpenHack would reject (origin/sec-fetch checks).
STRIP_REQUEST = {
    "host",
    "origin",
    "sec-fetch-site",
    "sec-fetch-mode",
    "sec-fetch-dest",
    "sec-fetch-user",
    "connection",
    "keep-alive",
    "content-length",
    "accept-encoding",  # httpx handles encoding itself
}

app = FastAPI(title="OpenHack Mobile", docs_url=None, redoc_url=None)
client = httpx.AsyncClient(base_url=UPSTREAM, timeout=30.0)

STARTED_AT = time.time()


# --------------------------------------------------------------------------
# بيانات تجريبية (تظهر فقط عندما لا توجد فحوصات حقيقية)
# --------------------------------------------------------------------------
def _demo_finding(
    fid: str,
    title: str,
    severity: str,
    cwe: str,
    file: str,
    line: int,
    summary: str,
    evidence: str,
    data_flow: str,
    impact: str,
    remediation: str,
    scan_id: str,
    project: str,
    root: str,
    validation: str = "validated",
) -> dict[str, Any]:
    return {
        "id": fid,
        "title": title,
        "severity": severity,
        "cwe": cwe,
        "file": file,
        "line": line,
        "endLine": line + 3,
        "summary": summary,
        "evidence": evidence,
        "dataFlow": data_flow,
        "impact": impact,
        "remediation": remediation,
        "validation": validation,
        "validationReason": "تمت مطابقة الدليل مع مسار التنفيذ في المصدر.",
        "poc": {
            "status": "unavailable",
            "reason": "البيانات التجريبية لا تتضمن نص برمجي تنفيذي؛ التشغيل يتم من لوحة التحكم الحقيقية.",
        },
        "status": "open",
        "note": "",
        "updatedAt": "2026-02-19T10:41:00.000Z",
        "key": f"{scan_id}:{fid}",
        "scanId": scan_id,
        "project": project,
        "root": root,
    }


_DEMO_ROOT_1 = "/demo/shop-api"
_DEMO_SCAN_1 = "demo0000000000000000000000000001"
_DEMO_ROOT_2 = "/demo/landing-page"
_DEMO_SCAN_2 = "demo0000000000000000000000000002"

DEMO_FINDINGS_1 = [
    _demo_finding(
        "f001",
        "حقن SQL عبر مُعامل الطلب في مسار الطلبات",
        "critical",
        "CWE-89",
        "src/routes/orders.js",
        42,
        "يُبنى استعلام SQL بإسقاط قيمة طلب المستخدم مباشرة داخل نص الاستعلام دون تهيئة المعاملات. "
        "يسمح لعميل غير مصادَق عليه باستخراج كل جدول orders و users أو تعديله.",
        "const q = `SELECT * FROM orders WHERE id = ${req.params.id}`;\ndb.query(q);",
        "req.params.id ← المسار ← db.query بدون معاملات مُهيّأة ← قاعدة البيانات",
        "قراءة وتعديل كامل بيانات العملاء (بطاقات، عناوين، طلبات) وتجاوز تسجيل الدخول.",
        "استخدم معاملات الاستعلام المُهيّأة: db.query('SELECT * FROM orders WHERE id = ?', [req.params.id]) "
        "وأضف طبقة تحقق من نوع المُدخلات.",
        _DEMO_SCAN_1,
        "shop-api",
        _DEMO_ROOT_1,
    ),
    _demo_finding(
        "f002",
        "مفتاح API مكتوب داخل المستودع",
        "high",
        "CWE-798",
        "config/stripe.js",
        7,
        "مفتاح سري للدفع (sk_live_...) مكتوب حرفيًا في الملف ويُرفع مع الكود. أي شخص يصل للمستودع يستطيع "
        "تنفيذ عمليات دفع باسم المشروع.",
        "const STRIPE_SECRET = 'sk_live_51H...EXAMPLE';",
        "المستودع ← git history ← أي مساهم أو قارئ للملف ← بوابة الدفع",
        "خسارة مالية مباشرة وتسريب بيانات دفع العملاء.",
        "انقل المفتاح إلى متغير بيئة (process.env.STRIPE_SECRET) وألغِ المفتاح المكشوف من تاريخ Git "
        "أوّلًا ثم أعد إصداره.",
        _DEMO_SCAN_1,
        "shop-api",
        _DEMO_ROOT_1,
    ),
    _demo_finding(
        "f003",
        "XSS مخزّن في صفحة نتائج البحث",
        "medium",
        "CWE-79",
        "src/views/search.js",
        88,
        "تُدرج عبارة البحث من قاعدة البيانات في DOM عبر innerHTML دون تنظيف، فيستطيع المهاجم "
        "تخزين سكربت يتعرض لكل زائر للنتائج.",
        "resultsEl.innerHTML = `<li>${hit.title}</li>`;",
        "مُدخل المستخدم ← قاعدة البيانات ← innerHTML ← متصفح الضحية",
        "سرقة جلسات المتصفح وانتحال هوية المستخدم داخل نطاق الموقع.",
        "استخدم textContent أو مكتبة تنظيف مدخلات (DOMPurify) قبل الإدراج.",
        _DEMO_SCAN_1,
        "shop-api",
        _DEMO_ROOT_1,
        validation="uncertain",
    ),
    _demo_finding(
        "f004",
        "غياب رؤوس أمان أساسية في الاستجابة",
        "low",
        "CWE-693",
        "src/server.js",
        15,
        "لا تضبط الخادمة رؤوس HSTS ولا X-Content-Type-Options ولا Content-Security-Policy، "
        "ما يزيد أثر أي ثغرة أخرى.",
        "app.use((req, res) => { res.setHeader('X-Powered-By', 'Express'); });",
        "الخادمة ← متصفح العميل",
        "تعزيز أثر هجمات الاحتيال عبر المحتوى وتنزيل الملفات الخبيثة.",
        "أضف helmet.js مع إعدادات مناسبة للنطاق.",
        _DEMO_SCAN_1,
        "shop-api",
        _DEMO_ROOT_1,
        validation="rejected",
    ),
]

DEMO_FINDINGS_2 = [
    _demo_finding(
        "f101",
        "تعطيل التحقق من الشهادات في عميل الويب الداخلي",
        "medium",
        "CWE-295",
        "net/client.js",
        23,
        "rejectUnauthorized: false يُعطّل التحقق من شهادة TLS لكل النداءات الخارجية.",
        "const agent = new https.Agent({ rejectUnauthorized: false });",
        "الاتصال الخارجي ← MitM على الشبكة",
        "اعتراض الرسائل الحساسة على الشبكات العامة.",
        "أعد تفعيل التحقق وثبّت شهادة الجذر الخاصة بالبيئة عبر NODE_EXTRA_CA_CERTS.",
        _DEMO_SCAN_2,
        "landing-page",
        _DEMO_ROOT_2,
    ),
]

DEMO_SCANS: list[dict[str, Any]] = [
    {
        "version": 1,
        "id": _DEMO_SCAN_1,
        "project": "shop-api",
        "root": _DEMO_ROOT_1,
        "model": "gpt-5-mini",
        "provider": "openai",
        "startedAt": "2026-02-19T10:00:00.000Z",
        "finishedAt": "2026-02-19T10:42:18.000Z",
        "state": "complete",
        "phase": "اكتمل الفحص",
        "inventory": {"files": 148, "bytes": 512340, "skipped": 3, "limited": False},
        "readFiles": ["src/routes/orders.js", "config/stripe.js", "src/views/search.js", "src/server.js"],
        "findings": DEMO_FINDINGS_1,
        "usage": {"input": 1_204_112, "output": 84_003, "requests": 96, "costUsd": 1.42},
        "events": [
            {"at": "2026-02-19T10:00:04.000Z", "message": "بدأ فحص مصدر المشروع"},
            {"at": "2026-02-19T10:41:50.000Z", "message": "تم تأكيد 3 نتائج ورفض 1"},
            {"at": "2026-02-19T10:42:18.000Z", "message": "اكتمل الفحص"},
        ],
    },
    {
        "version": 1,
        "id": _DEMO_SCAN_2,
        "project": "landing-page",
        "root": _DEMO_ROOT_2,
        "model": "gpt-5-mini",
        "provider": "openai",
        "startedAt": "2026-02-17T08:30:00.000Z",
        "finishedAt": "2026-02-17T08:35:44.000Z",
        "state": "complete",
        "phase": "اكتمل الفحص",
        "inventory": {"files": 42, "bytes": 96000, "skipped": 0, "limited": False},
        "readFiles": ["net/client.js"],
        "findings": DEMO_FINDINGS_2,
        "usage": {"input": 310_000, "output": 21_000, "requests": 24, "costUsd": 0.31},
        "events": [{"at": "2026-02-17T08:35:44.000Z", "message": "اكتمل الفحص"}],
    },
]


def _is_demo_scan(scan_id: str) -> bool:
    return scan_id in {_DEMO_SCAN_1, _DEMO_SCAN_2}


# --------------------------------------------------------------------------
# الوكيل (proxy) إلى OpenHack
# --------------------------------------------------------------------------
async def _proxy(path: str, request: Request) -> Response:
    url = f"/api/{path}"
    if request.url.query:
        url += f"?{request.url.query}"

    headers: dict[str, str] = {
        k: v
        for k, v in request.headers.items()
        if k.lower() not in STRIP_REQUEST
    }
    headers["host"] = UPSTREAM_HOST
    body = await request.body()
    if request.method != "GET":
        # حارس التغييرات الخاص بلوحة التحكم
        headers.setdefault("x-openhack-client", "dashboard")
        headers.setdefault("content-type", "application/json")

    try:
        upstream = await client.request(request.method, url, headers=headers, content=body)
    except httpx.HTTPError:
        return JSONResponse(
            {"error": "تعذّر الوصول إلى لوحة OpenHack. تأكد من تشغيلها.", "offline": True},
            status_code=503,
        )

    excluded = {"content-encoding", "content-length", "transfer-encoding", "connection"}
    out_headers = {k: v for k, v in upstream.headers.items() if k.lower() not in excluded}
    return Response(
        content=upstream.content,
        status_code=upstream.status_code,
        headers=out_headers,
        media_type=upstream.headers.get("content-type", "application/json"),
    )


# --------------------------------------------------------------------------
# المسارات
# --------------------------------------------------------------------------
@app.get("/api/app/status")
async def app_status() -> dict[str, Any]:
    """حالة التطبيق: الاتصال بـ OpenHack + جاهزية المزوّد + هل نعرض بيانات تجريبية."""
    health: dict[str, Any] | None = None
    settings: dict[str, Any] | None = None
    scans_empty = True
    try:
        health = (await client.get("/api/health", headers={"host": UPSTREAM_HOST})).json()
        settings = (
            await client.get("/api/settings", headers={"host": UPSTREAM_HOST})
        ).json()
        scans = (
            await client.get("/api/scans", headers={"host": UPSTREAM_HOST})
        ).json()
        scans_empty = not scans.get("scans")
    except (httpx.HTTPError, ValueError):
        pass

    return {
        "app": "openhack-mobile",
        "uptimeSeconds": int(time.time() - STARTED_AT),
        "openhack": health,
        "providers": (settings or {}).get("settings", {}).get("providers"),
        "model": (settings or {}).get("settings", {}).get("model"),
        "demo": health is None or scans_empty,
        "demoReason": (
            None
            if health and not scans_empty
            else "لا توجد فحوصات حقيقية بعد — يلزم مفتاح API لبدء فحص."
        ),
    }


@app.api_route(
    "/api/{path:path}",
    methods=["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"],
)
async def api_proxy(path: str, request: Request) -> Response:
    method = request.method.upper()

    # بيانات تجريبية للقراءة عندما لا توجد فحوصات حقيقية
    if method == "GET":
        if path in ("scans", "findings"):
            resp = await _proxy(path, request)
            if resp.status_code == 200:
                try:
                    data = json.loads(resp.body) if resp.body else None
                except ValueError:
                    data = None
                if data is not None:
                    list_key = "scans" if path == "scans" else "findings"
                    if not data.get(list_key):
                        payload = (
                            {"scans": DEMO_SCANS, "demo": True}
                            if path == "scans"
                            else {"findings": DEMO_FINDINGS_1 + DEMO_FINDINGS_2, "demo": True}
                        )
                        return JSONResponse(payload)
            return resp
        seg = path.split("/")
        if seg[0] == "scans" and len(seg) == 2 and _is_demo_scan(seg[1]):
            scan = next(s for s in DEMO_SCANS if s["id"] == seg[1])
            return JSONResponse({"scan": scan, "demo": True})
        if (
            seg[0] == "scans"
            and len(seg) == 3
            and seg[2] == "findings"
            and _is_demo_scan(seg[1])
        ):
            scan = next(s for s in DEMO_SCANS if s["id"] == seg[1])
            return JSONResponse({"findings": scan["findings"], "demo": True})
        if seg[0] == "findings" and len(seg) == 2:
            key = seg[1]
            scan_id = key.split(":")[0]
            if _is_demo_scan(scan_id):
                for scan in DEMO_SCANS:
                    for f in scan["findings"]:
                        if f["key"] == key:
                            return JSONResponse({"finding": f, "demo": True})

    # تغييرات على بيانات تجريبية → مرفوضة بلغة واضحة
    if method != "GET":
        parts = path.split("/")
        target = parts[1] if len(parts) > 1 else ""
        if _is_demo_scan(target) or (parts[0] == "findings" and _is_demo_scan(target.split(":")[0])):
            return JSONResponse(
                {"error": "هذه بيانات تجريبية للعرض فقط. اربط مفتاح API في OpenHack لإجراء تغييرات حقيقية."},
                status_code=409,
            )

    return await _proxy(path, request)


@app.api_route("/", methods=["GET", "HEAD"])
async def index():
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/manifest.webmanifest")
async def manifest():
    return Response(
        (STATIC_DIR / "manifest.webmanifest").read_bytes(),
        media_type="application/manifest+json",
    )


@app.get("/sw.js")
async def service_worker():
    return Response(
        (STATIC_DIR / "sw.js").read_text(),
        media_type="application/javascript",
        headers={"Service-Worker-Allowed": "/"},
    )


@app.get("/static/{asset:path}")
async def static_assets(asset: str):
    target = (STATIC_DIR / asset).resolve()
    if not str(target).startswith(str(STATIC_DIR.resolve())) or not target.is_file():
        return JSONResponse({"error": "Not found"}, status_code=404)
    return FileResponse(target)


@app.get("/favicon.ico")
async def favicon():
    return FileResponse(STATIC_DIR / "icons" / "icon-192.png")


# خدمة الملفات الجذرية (بنفس أسماء الملفات في static/) — للتوافق مع النسخة المنشورة
# على Cloudflare حيث تكون المجلد الجذر للموقع هو مجلد static.
# يُسجَّل أخيرًا حتى لا يحجب مسارات /api و /manifest و /sw الأعلاه.
app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="root")
