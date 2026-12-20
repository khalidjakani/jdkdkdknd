/* OpenHack Mobile — منطق التطبيق */
"use strict";

const SEV_ORDER = { critical: 0, high: 1, medium: 2, low: 3 };
const SEV_LABEL = { critical: "حرج", high: "عالٍ", medium: "متوسط", low: "منخفض" };
const STATE_LABEL = {
  running: "قيد التشغيل",
  complete: "مكتمل",
  cancelled: "ملغى",
  failed: "فشل",
  partial: "جزئي",
};
const STATUS_LABEL = { open: "مفتوح", resolved: "محلول", dismissed: "متجاهَل" };
const VALIDATION_LABEL = { validated: "مؤكد", rejected: "مرفوض", uncertain: "غير مؤكد" };

const state = {
  tab: "scans",
  view: null, // {type:'scan', id} | {type:'finding', key}
  scans: [],
  findings: [],
  status: null,
  demo: false,
  loading: true,
  online: false,
  static: false, // true = نسخة منشورة تقرأ data.json (بدون خادم)
};

const $ = (sel) => document.querySelector(sel);
const main = $("#main");
let toastTimer = null;

function toast(msg) {
  const el = $("#toast");
  el.textContent = msg;
  el.classList.remove("hidden");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.add("hidden"), 2600);
}

async function api(path, options = {}) {
  const res = await fetch(path, {
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    ...options,
  });
  let data = null;
  try { data = await res.json(); } catch (_) { /* non-JSON */ }
  if (!res.ok) {
    const err = new Error((data && data.error) || `خطأ ${res.status}`);
    err.data = data;
    err.status = res.status;
    throw err;
  }
  return data;
}

function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g, (c) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  })[c]);
}

function relTime(iso) {
  if (!iso) return "—";
  const diff = (new Date(iso).getTime() - Date.now()) / 1000;
  const abs = Math.abs(diff);
  const rtf = new Intl.RelativeTimeFormat("ar", { numeric: "auto" });
  if (abs < 60) return rtf.format(Math.round(diff), "second");
  if (abs < 3600) return rtf.format(Math.round(diff / 60), "minute");
  if (abs < 86400) return rtf.format(Math.round(diff / 3600), "hour");
  if (abs < 2592000) return rtf.format(Math.round(diff / 86400), "day");
  return new Date(iso).toLocaleDateString("ar");
}

function fmtNum(n) {
  if (n == null) return "—";
  return new Intl.NumberFormat("en-US").format(n);
}

function sevChip(sev) {
  return `<span class="chip sev-${esc(sev)}">${SEV_LABEL[sev] || esc(sev)}</span>`;
}

function statusChip(st) {
  return `<span class="chip st-${esc(st)}">${STATUS_LABEL[st] || esc(st)}</span>`;
}

function stateChip(st) {
  return `<span class="chip state-${esc(st)}">${STATE_LABEL[st] || esc(st)}</span>`;
}

/* ---------------- data loading ---------------- */

function applyData(status, scans, findings, isStatic) {
  state.status = status;
  state.online = true;
  state.static = !!isStatic;
  state.demo = !!status.demo || !!scans.demo || !!findings.demo;
  state.scans = scans.scans || [];
  state.findings = (findings.findings || []).sort(
    (a, b) => (SEV_ORDER[a.severity] ?? 9) - (SEV_ORDER[b.severity] ?? 9)
  );
  $("#connDot").classList.remove("off");
  const banner = $("#demoBanner");
  if (state.demo) {
    $("#demoReason").textContent = status.demoReason || "لا توجد فحوصات حقيقية بعد.";
    banner.classList.remove("hidden");
  } else {
    banner.classList.add("hidden");
  }
  const openCount = state.findings.filter((f) => (f.status || "open") === "open").length;
  const badge = $("#findingsBadge");
  badge.textContent = openCount > 99 ? "99+" : String(openCount);
  badge.classList.toggle("hidden", openCount === 0);
}

// بيانات حية عبر raw.githubusercontent (تعمل من أي استضافة ثابتة)
const RAW_DATA_URL =
  "https://raw.githubusercontent.com/khalidjakani/jakani/arena/7adad9bb-jakani/openhack-mobile/static/data.json";

async function fetchStaticData() {
  for (const url of [RAW_DATA_URL, "./data.json"]) {
    try {
      const res = await fetch(url, { cache: "no-store" });
      if (!res.ok) continue;
      const data = await res.json();
      if (data && data.status) return data;
    } catch (_) {
      /* جرّب المصدر التالي */
    }
  }
  return null;
}

async function loadAll(silent = false) {
  if (!silent) {
    state.loading = true;
    render();
  }
  // نسخة ملف واحد (OpenHack-App.html): بيانات مضمّنة داخل الملف — تعمل فوراً
  if (window.__EMBEDDED_DATA) {
    const d = window.__EMBEDDED_DATA;
    applyData(d.status, d.scans, d.findings, true);
    state.loading = false;
    render();
    return;
  }
  // النسخة المنشورة (GitHub Pages / Cloudflare): لا خادم — اقرأ ملف البيانات
  if (state.static) {
    const data = await fetchStaticData();
    if (data) {
      applyData(data.status, data.scans, data.findings, true);
      state.loading = false;
    } else {
      state.loading = false;
      state.online = false;
      $("#connDot").classList.add("off");
      toast("تعذّر قراءة ملف البيانات");
    }
    render();
    return;
  }
  try {
    const [status, scans, findings] = await Promise.all([
      api("/api/app/status"),
      api("/api/scans"),
      api("/api/findings"),
    ]);
    applyData(status, scans, findings, false);
    state.loading = false;
  } catch (e) {
    // لا خادم مباشر — اقرأ البيانات من المصدر الثابت
    const data = await fetchStaticData();
    if (data) {
      applyData(data.status, data.scans, data.findings, true);
      state.loading = false;
    } else {
      state.loading = false;
      state.online = false;
      $("#connDot").classList.add("off");
      toast(e.message || "تعذّر الاتصال");
    }
  }
  render();
}

/* ---------------- rendering ---------------- */

function render() {
  if (state.view && state.view.type === "scan") return renderScanDetail();
  if (state.view && state.view.type === "finding") return renderFindingDetail();
  document.querySelectorAll(".tab").forEach((t) =>
    t.classList.toggle("active", t.dataset.tab === state.tab)
  );
  if (state.tab === "scans") renderScans();
  else if (state.tab === "findings") renderFindings();
  else renderStatus();
}

function skeletons(n = 4) {
  return `<div class="pull-hint" id="pullHint">اسحب للتحديث…</div>` +
    Array.from({ length: n }, () => `<div class="skeleton"></div>`).join("");
}

function findingCard(f) {
  return `
  <div class="card" data-finding="${esc(f.key)}">
    <div class="card-top">
      <div style="flex:1">
        <p class="card-title">${esc(f.title)}</p>
        <p class="card-sub">${esc(f.file)}:${esc(f.line)}</p>
      </div>
      ${sevChip(f.severity)}
    </div>
    <div class="card-meta">
      ${statusChip(f.status || "open")}
      <span class="chip">${esc(f.cwe || "")}</span>
      ${f.validation ? `<span class="chip">${VALIDATION_LABEL[f.validation] || esc(f.validation)}</span>` : ""}
      <span class="chip">${esc(f.project || "")}</span>
    </div>
  </div>`;
}

function scanCard(s) {
  const counts = { critical: 0, high: 0, medium: 0, low: 0 };
  (s.findings || []).forEach((f) => { if (counts[f.severity] != null) counts[f.severity]++; });
  const chips = ["critical", "high", "medium", "low"]
    .filter((k) => counts[k] > 0)
    .map((k) => `<span class="chip sev-${k}">${counts[k]} ${SEV_LABEL[k]}</span>`)
    .join("");
  return `
  <div class="card" data-scan="${esc(s.id)}">
    <div class="card-top">
      <div style="flex:1">
        <p class="card-title">${esc(s.project)}</p>
        <p class="card-sub">${esc(s.root || "")}</p>
      </div>
      ${stateChip(s.state)}
    </div>
    <div class="card-meta">
      <span class="chip">${relTime(s.startedAt)}</span>
      <span class="chip">${(s.findings || []).length} نتائج</span>
      ${chips}
      ${s.usage && s.usage.costUsd != null ? `<span class="chip cost">$${s.usage.costUsd.toFixed(2)}</span>` : ""}
    </div>
  </div>`;
}

function renderScans() {
  if (state.loading) { main.innerHTML = skeletons(); return; }
  const items = state.scans;
  main.innerHTML = `
    <div class="view-head">
      <h1>الفحوصات</h1>
      <p>${items.length} فحصًا · ${state.demo ? "بيانات تجريبية" : "بيانات حقيقية من OpenHack"}</p>
    </div>
    ${items.length ? items.map(scanCard).join("") : emptyBox("🧪", "لا توجد فحوصات بعد.", "شغّل أول فحص من لوحة OpenHack أو من تبويب الحالة.")}`;
}

function renderFindings() {
  if (state.loading) { main.innerHTML = skeletons(); return; }
  const items = state.findings;
  main.innerHTML = `
    <div class="view-head">
      <h1>النتائج</h1>
      <p>${items.length} نتيجة · مرتبة حسب الخطورة</p>
    </div>
    ${items.length ? items.map(findingCard).join("") : emptyBox("🛡️", "لا توجد نتائج بعد.", "ستظهر هنا نتائج الفحوصات المؤكدة.")}`;
}

function renderStatus() {
  const st = state.status || {};
  const oh = st.openhack;
  const openCount = state.findings.filter((f) => (f.status || "open") === "open").length;
  const severe = state.findings.filter((f) => f.severity === "critical" || f.severity === "high").length;
  const providers = st.providers || [];
  main.innerHTML = `
    <div class="view-head">
      <h1>الحالة</h1>
      <p>${state.online ? "متصل بلوحة OpenHack" : "غير متصل بلوحة OpenHack"}</p>
    </div>
    <div class="stat-grid">
      <div class="stat"><div class="num">${state.scans.length}</div><div class="lbl">فحوصات</div></div>
      <div class="stat"><div class="num">${openCount}</div><div class="lbl">نتائج مفتوحة</div></div>
      <div class="stat"><div class="num">${severe}</div><div class="lbl">حرجة / عالية</div></div>
      <div class="stat"><div class="num">${oh ? esc(oh.version || "—") : "—"}</div><div class="lbl">إصدار OpenHack</div></div>
    </div>
    <div class="section">
      <h3>الاتصال</h3>
      <div class="kv"><span class="k">لوحة OpenHack</span><span class="v">${state.online ? "✅ تعمل" : "❌ متوقفة"}</span></div>
      <div class="kv"><span class="k">مصدر البيانات</span><span class="v">${state.static ? "ملف ثابت (نسخة منشورة)" : "مباشر عبر API"}</span></div>
      <div class="kv"><span class="k">مجلد البيانات</span><span class="v">${esc(oh ? oh.home : "—")}</span></div>
      <div class="kv"><span class="k">فحوصات نشطة</span><span class="v">${oh ? oh.activeScans : "—"}</span></div>
      <div class="kv"><span class="k">النموذج الحالي</span><span class="v">${esc(st.model || "—")}</span></div>
      <div class="kv"><span class="k">وضع العرض</span><span class="v">${st.demo ? "تجريبي ⚠︎" : "حقيقي ✓"}</span></div>
    </div>
    <div class="section">
      <h3>مزوّدو الذكاء الاصطناعي</h3>
      ${providers.length
        ? providers.map((p) => `
          <div class="provider-row">
            <span>${esc(p.id)}</span>
            <span class="${p.ready ? "ready" : "not-ready"}">${p.ready ? "✓ جاهز" : "غير جاهز"}</span>
          </div>`).join("")
        : `<p style="color:var(--muted);font-size:13.5px;margin:0">تعذّر قراءة حالة المزوّدين.</p>`}
      <p style="color:var(--muted);font-size:12.5px;margin:10px 0 0;line-height:1.8">
        لبدء فحص حقيقي: افتح إعدادات OpenHack وأضف مفتاح API (OpenAI / Anthropic …) ثم أعد المحاولة.
      </p>
    </div>
    <div class="install-hint">
      📲 <strong>ثبّت التطبيق على هاتفك:</strong><br/>
      من قائمة المتصفح اختر <em>«إضافة إلى الشاشة الرئيسية»</em> / <em>«Install app»</em>
      ليظهر OpenHack كتطبيق مستقل بأيقونته الخاصة.
    </div>`;
}

function emptyBox(icon, title, sub) {
  return `<div class="empty"><span class="big">${icon}</span><strong>${esc(title)}</strong><br/>${esc(sub)}</div>`;
}

function renderScanDetail() {
  const s = state.scans.find((x) => x.id === state.view.id);
  if (!s) { state.view = null; return render(); }
  const findings = (s.findings || []).slice().sort(
    (a, b) => (SEV_ORDER[a.severity] ?? 9) - (SEV_ORDER[b.severity] ?? 9)
  );
  const u = s.usage || {};
  main.innerHTML = `
    <button class="back-btn" id="backBtn">→ رجوع</button>
    <div class="view-head">
      <h1>${esc(s.project)}</h1>
      <p>${esc(s.root || "")}</p>
    </div>
    <div class="detail-meta">
      ${stateChip(s.state)}
      <span class="chip">${relTime(s.startedAt)}</span>
      <span class="chip">${esc(s.model || "")}</span>
      <span class="chip">${findings.length} نتائج</span>
    </div>
    <div class="section">
      <h3>تفاصيل الفحص</h3>
      <div class="kv"><span class="k">الحالة</span><span class="v">${esc(s.phase || STATE_LABEL[s.state] || "")}</span></div>
      <div class="kv"><span class="k">الملفات المفحوصة</span><span class="v">${fmtNum(s.inventory ? s.inventory.files : "—")}</span></div>
      <div class="kv"><span class="k">الطلبات للنموذج</span><span class="v">${fmtNum(u.requests)}</span></div>
      <div class="kv"><span class="k">التكلفة التقديرية</span><span class="v">${u.costUsd != null ? "$" + u.costUsd.toFixed(2) : "—"}</span></div>
      <div class="kv"><span class="k">الانتهاء</span><span class="v">${s.finishedAt ? relTime(s.finishedAt) : "—"}</span></div>
    </div>
    <div class="view-head" style="margin-top:16px"><h1 style="font-size:17px">نتائج هذا الفحص</h1></div>
    ${findings.length ? findings.map(findingCard).join("") : emptyBox("✨", "لا نتائج في هذا الفحص.", "لم يعثر الفحص على ثغرات مؤكدة.")}`;
  $("#backBtn").onclick = () => { state.view = null; render(); };
}

function renderFindingDetail() {
  const key = state.view.key;
  const f =
    state.findings.find((x) => x.key === key) ||
    state.scans.flatMap((s) => s.findings || []).find((x) => x.key === key);
  if (!f) { state.view = null; return render(); }
  const st = f.status || "open";
  main.innerHTML = `
    <button class="back-btn" id="backBtn">→ رجوع</button>
    <div class="detail-meta">
      ${sevChip(f.severity)}
      ${statusChip(st)}
      <span class="chip">${esc(f.cwe || "")}</span>
      ${f.validation ? `<span class="chip">${VALIDATION_LABEL[f.validation] || esc(f.validation)}</span>` : ""}
    </div>
    <h1 class="detail-title">${esc(f.title)}</h1>
    <div class="section">
      <div class="kv"><span class="k">الملف</span><span class="v">${esc(f.file)}:${esc(f.line)}${f.endLine && f.endLine !== f.line ? "-" + esc(f.endLine) : ""}</span></div>
      <div class="kv"><span class="k">المشروع</span><span class="v">${esc(f.project || "—")}</span></div>
      <div class="kv"><span class="k">الفحص</span><span class="v">${esc(f.scanId || "")}</span></div>
    </div>
    <div class="section"><h3>الملخص</h3><p>${esc(f.summary || "")}</p></div>
    <div class="section code"><h3>الدليل من المصدر</h3><p>${esc(f.evidence || "")}</p></div>
    <div class="section"><h3>مسار الهجوم</h3><p>${esc(f.dataFlow || "")}</p></div>
    <div class="section"><h3>الأثر</h3><p>${esc(f.impact || "")}</p></div>
    <div class="section"><h3>التوصية</h3><p>${esc(f.remediation || "")}</p></div>
    <div class="triage">
      <button data-status="open" class="open ${st === "open" ? "on" : ""}">فتح</button>
      <button data-status="resolved" class="resolved ${st === "resolved" ? "on" : ""}">حلّ</button>
      <button data-status="dismissed" class="dismissed ${st === "dismissed" ? "on" : ""}">تجاهل</button>
    </div>`;
  $("#backBtn").onclick = () => { state.view = null; render(); };
  main.querySelectorAll(".triage button").forEach((btn) => {
    btn.onclick = async () => {
      const next = btn.dataset.status;
      if (next === st) return;
      if (state.static) {
        toast("النسخة المنشورة للعرض فقط — عدّل الحالة من داخل Arena");
        return;
      }
      btn.disabled = true;
      try {
        await api(`/api/findings/${encodeURIComponent(key)}`, {
          method: "PATCH",
          body: JSON.stringify({ status: next }),
        });
        // تحديث محلي
        const target = state.findings.find((x) => x.key === key);
        if (target) target.status = next;
        state.scans.forEach((s) => (s.findings || []).forEach((x) => { if (x.key === key) x.status = next; }));
        toast(`تم: ${STATUS_LABEL[next]}`);
        render();
      } catch (e) {
        toast(e.message || "تعذّر التحديث");
        btn.disabled = false;
      }
    };
  });
}

/* ---------------- events ---------------- */

document.querySelectorAll(".tab").forEach((btn) => {
  btn.addEventListener("click", () => {
    state.tab = btn.dataset.tab;
    state.view = null;
    render();
  });
});

main.addEventListener("click", (e) => {
  const scanEl = e.target.closest("[data-scan]");
  if (scanEl) {
    state.view = { type: "scan", id: scanEl.dataset.scan };
    render();
    main.scrollIntoView({ behavior: "instant", block: "start" });
    window.scrollTo(0, 0);
    return;
  }
  const findEl = e.target.closest("[data-finding]");
  if (findEl) {
    state.view = { type: "finding", key: findEl.dataset.finding };
    render();
    window.scrollTo(0, 0);
  }
});

$("#refreshBtn").addEventListener("click", async () => {
  const btn = $("#refreshBtn");
  btn.classList.add("spin");
  await loadAll(true);
  btn.classList.remove("spin");
  toast("تم التحديث");
});

/* سحب للتحديث */
let pullStart = null;
document.addEventListener("touchstart", (e) => {
  if (window.scrollY === 0 && !state.view) pullStart = e.touches[0].clientY;
}, { passive: true });
document.addEventListener("touchmove", (e) => {
  if (pullStart == null) return;
  const dy = e.touches[0].clientY - pullStart;
  const hint = $("#pullHint");
  if (hint && dy > 60) hint.classList.add("show");
}, { passive: true });
document.addEventListener("touchend", async (e) => {
  if (pullStart == null) return;
  const dy = (e.changedTouches[0].clientY - pullStart);
  pullStart = null;
  const hint = $("#pullHint");
  if (hint) hint.classList.remove("show");
  if (dy > 90) {
    await loadAll(true);
    toast("تم التحديث");
  }
}, { passive: true });

/* service worker */
if ("serviceWorker" in navigator) {
  navigator.serviceWorker.register("./sw.js").catch(() => {});
}

/* auto refresh كل 30 ثانية عندما التبويب مرئي */
setInterval(() => {
  if (!document.hidden && !state.view) loadAll(true);
}, 30000);

loadAll();
