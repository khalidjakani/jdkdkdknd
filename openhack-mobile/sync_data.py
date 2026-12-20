"""
مزامنة بيانات OpenHack إلى ملف data.json داخل المستودع.

الغرض: النسخة المنشورة على Cloudflare (صفحة ثابتة) لا تستطيع الوصول إلى
الساندبوكس مباشرة، فتقرأ data.json من نفس الموقع. هذا السكربت يجلب البيانات
من خادم الجوال المحلي (127.0.0.1:8080) ويدفع الملف إلى فرع الجلسة الحالي
عندما تتغير البيانات فعليًا (بدون commits عند لا تغيير).

التشغيل: python sync_data.py   (يعمل في حلقة مستمرة)
"""

from __future__ import annotations

import json
import subprocess
import time
import urllib.request
from pathlib import Path

REPO = Path("/home/user/jakani")
OUT = REPO / "openhack-mobile" / "static" / "data.json"
BRANCH = "arena/7adad9bb-jakani"
INTERVAL_SECONDS = 300  # كل 5 دقائق
LOCAL = "http://127.0.0.1:8080"


def fetch(path: str) -> dict:
    req = urllib.request.Request(
        f"{LOCAL}{path}", headers={"Host": "127.0.0.1:8080"}
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.load(resp)


def snapshot() -> dict:
    status = fetch("/api/app/status")
    scans = fetch("/api/scans")
    findings = fetch("/api/findings")
    # حقول متطايرة لا تُعد تغييرًا حقيقيًا في المحتوى
    status.pop("uptimeSeconds", None)
    return {
        "fetchedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "demo": bool(status.get("demo") or scans.get("demo") or findings.get("demo")),
        "status": status,
        "scans": scans.get("scans", []),
        "findings": findings.get("findings", []),
    }


def signature(data: dict) -> str:
    stripped = {k: v for k, v in data.items() if k != "fetchedAt"}
    return json.dumps(stripped, sort_keys=True, ensure_ascii=False)


def git(*args: str, check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", "-C", str(REPO), *args],
        capture_output=True,
        text=True,
        check=check,
    )


def publish(data: dict) -> None:
    OUT.write_text(
        json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    git("add", "openhack-mobile/static/data.json")
    commit = git(
        "-c", "user.name=OpenHack Sync",
        "-c", "user.email=sync@openhack.local",
        "commit", "-m", "chore(data): sync OpenHack snapshot",
        check=False,
    )
    if commit.returncode != 0:
        print("[sync] لا تغييرات جديدة", flush=True)
        return
    # اسحب آخر المستجدات أولًا لتجنب تعارض الدفع مع commits أخرى
    git("pull", "--rebase", "origin", BRANCH, check=False)
    push = git("push", "origin", BRANCH, check=False)
    if push.returncode == 0:
        print(f"[sync] ✅ تم دفع نسخة جديدة: {data['fetchedAt']}", flush=True)
    else:
        print(f"[sync] ❌ فشل الدفع: {push.stderr.strip()[:300]}", flush=True)


def main() -> None:
    print(f"[sync] بدء المزامنة كل {INTERVAL_SECONDS}s → {OUT}", flush=True)
    last_signature: str | None = None
    while True:
        try:
            data = snapshot()
            sig = signature(data)
            if sig != last_signature:
                publish(data)
                last_signature = sig
            else:
                print(f"[sync] لا تغيير ({data['fetchedAt']})", flush=True)
        except Exception as error:  # noqa: BLE001 — حلقة مستمرة لا يجب أن تموت
            print(f"[sync] خطأ: {error}", flush=True)
        time.sleep(INTERVAL_SECONDS)


if __name__ == "__main__":
    main()
