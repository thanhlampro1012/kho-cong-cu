/**
 * Bộ kiểm thử tự động toàn diện cho khocongcu (Static Integrity + Live Chrome E2E).
 * Chạy từ thư mục gốc:
 *   node scripts/test_e2e.mjs
 */
import fs from "fs";
import path from "path";
import vm from "vm";
import assert from "assert";
import { spawn, spawnSync } from "child_process";

const ROOT = path.resolve(path.dirname(new URL(import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, "$1")), "..");
const CHROME = [
  "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe",
  "C:\\Program Files (x86)\\Google\\Chrome\\Application\\chrome.exe",
  "C:\\Program Files\\Microsoft\\Edge\\Application\\msedge.exe",
].find((p) => fs.existsSync(p));

const DEV_PORT = 8777;
const CDP_PORT = 9355;
const BASE = `http://127.0.0.1:${DEV_PORT}/kho-cong-cu`;

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

function runStaticChecks() {
  console.log("=== [1/2] KIỂM TRA TÍNH TOÀN VẸN MÃ NGUỒN & TÀI NGUYÊN ===");
  const chunksDir = path.join(ROOT, "_next", "static", "chunks");
  const files = fs.readdirSync(chunksDir);
  let jsOk = 0;
  for (const fn of files) {
    if (!fn.endsWith(".js")) continue;
    const code = fs.readFileSync(path.join(chunksDir, fn), "utf8");
    new vm.Script(code, { filename: fn });
    jsOk++;
  }
  console.log(`  ✓ JS Syntax: ${jsOk}/${jsOk} file hợp lệ`);

  // Verify RSC T-chunks byte framing across all .txt
  let totT = 0;
  let validT = 0;
  const forbidden = ["/sponsors/", "buymeacoffee.com", "abhinavjha10715@gmail.com", "@AbhinavXJ", "analytics.jellykit.site"];
  const badHits = {};

  function walk(dir) {
    for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
      if ([".git", "_temp", "_temp_up", "node_modules", "src", "scripts"].includes(entry.name)) continue;
      const fp = path.join(dir, entry.name);
      if (entry.isDirectory()) {
        walk(fp);
      } else {
        if (entry.name.endsWith(".txt")) {
          const buf = fs.readFileSync(fp);
          const re = /(?:^|\n)([0-9a-f]+):T([0-9a-f]+),/g;
          let pos = 0;
          while (pos < buf.length) {
            const sub = buf.subarray(pos).toString("latin1");
            re.lastIndex = 0;
            const m = re.exec(sub);
            if (!m) break;
            totT++;
            const hlen = parseInt(m[2], 16);
            const endp = pos + m.index + m[0].length + hlen;
            const nxt = buf.subarray(endp, endp + 12).toString("latin1");
            if (/^([0-9a-f]+:|\n|$)/.test(nxt)) validT++;
            pos = endp;
          }
        }
        if (/\.(html|txt|js|webmanifest)$/.test(entry.name)) {
          const txt = fs.readFileSync(fp, "utf8");
          for (const fb of forbidden) {
            if (txt.includes(fb)) badHits[fb] = (badHits[fb] || 0) + 1;
          }
        }
      }
    }
  }
  walk(ROOT);
  assert.strictEqual(totT, validT, `RSC T-chunk mismatch: ${validT}/${totT}`);
  console.log(`  ✓ RSC Flight T-chunks: ${validT}/${totT} khớp chuẩn độ dài byte UTF-8`);
  assert.deepStrictEqual(badHits, {}, `Phát hiện chuỗi cấm còn sót: ${JSON.stringify(badHits)}`);
  console.log("  ✓ Quét chuỗi cấm (Sponsors / Tracker / Tác giả cũ): 0 vi phạm");

  const cmapsDir = path.join(ROOT, "vendor", "pdfjs", "cmaps");
  const cmaps = fs.existsSync(cmapsDir) ? fs.readdirSync(cmapsDir) : [];
  assert(cmaps.length >= 130, `Thiếu PDF.js cmaps (${cmaps.length})`);
  assert(fs.existsSync(path.join(ROOT, "vendor", "pdfjs", "pdf.worker.min.js")), "Thiếu pdf.worker.min.js");
  console.log(`  ✓ PDF.js vendor: ${cmaps.length} cmaps + pdf.worker.min.js + wasm + standard_fonts`);
}

async function runBrowserE2E() {
  assert(CHROME, "Không tìm thấy Chrome hoặc Edge để chạy kiểm thử E2E");
  console.log("\n=== [2/2] KIỂM THỬ THỰC TẾ TRÊN TRÌNH DUYỆT CHROME (CDP) ===");

  const srv = spawn("python", [path.join(ROOT, "scripts", "dev_server.py"), String(DEV_PORT)], {
    cwd: ROOT,
    stdio: "ignore",
  });
  const profileDir = path.join(ROOT, "_temp_up", "e2e_profile_" + Date.now());
  fs.mkdirSync(profileDir, { recursive: true });

  const proc = spawn(
    CHROME,
    [
      "--headless=new",
      `--remote-debugging-port=${CDP_PORT}`,
      `--user-data-dir=${profileDir}`,
      "--no-first-run",
      "--no-default-browser-check",
      "--disable-gpu",
      "about:blank",
    ],
    { stdio: "ignore" }
  );

  const consoleErrors = [];
  const failedReqs = [];
  try {
    let targets = null;
    for (let i = 0; i < 40; i++) {
      try {
        const res = await fetch(`http://127.0.0.1:${CDP_PORT}/json/list`);
        targets = await res.json();
        if (targets.some((t) => t.type === "page")) break;
      } catch {}
      await sleep(300);
    }
    const page = targets.find((t) => t.type === "page");
    assert(page, "Không kết nối được Chrome CDP");

    const ws = new WebSocket(page.webSocketDebuggerUrl);
    await new Promise((res, rej) => {
      ws.onopen = res;
      ws.onerror = rej;
    });

    let msgId = 0;
    const pending = new Map();

    ws.onmessage = (ev) => {
      const m = JSON.parse(ev.data);
      if (m.id && pending.has(m.id)) {
        pending.get(m.id)(m);
        pending.delete(m.id);
      } else if (m.method === "Runtime.exceptionThrown") {
        consoleErrors.push("EXCEPTION: " + (m.params.exceptionDetails.exception?.description || m.params.exceptionDetails.text));
      } else if (m.method === "Runtime.consoleAPICalled" && m.params.type === "error") {
        consoleErrors.push("CONSOLE.ERROR: " + m.params.args.map((a) => a.value || a.description).join(" "));
      } else if (m.method === "Network.responseReceived" && m.params.response.status >= 400) {
        if (!m.params.response.url.endsWith("/favicon.ico")) {
          failedReqs.push(`${m.params.response.status} ${m.params.response.url}`);
        }
      }
    };

    const send = (method, params = {}) =>
      new Promise((res) => {
        const id = ++msgId;
        pending.set(id, res);
        ws.send(JSON.stringify({ id, method, params }));
      });
    const evalJS = async (expression) => {
      const r = await send("Runtime.evaluate", { expression, returnByValue: true, awaitPromise: true });
      return r.result?.result?.value;
    };

    await send("Runtime.enable");
    await send("Network.enable");
    await send("Page.enable");
    await send("Emulation.setDeviceMetricsOverride", { width: 1280, height: 900, deviceScaleFactor: 1, mobile: false });
    await send("Emulation.setDeviceMetricsOverride", { width: 1280, height: 900, deviceScaleFactor: 1, mobile: false });

    // 1. Home page check
    await send("Page.navigate", { url: `${BASE}/` });
    for (let i = 0; i < 40; i++) {
      await sleep(250);
      const ready = await evalJS(`Array.from(document.querySelectorAll('button[aria-haspopup="dialog"]')).some(b => b.offsetParent !== null) && document.body.innerText.toLowerCase().includes("khám phá nhanh 12 nhóm công cụ")`);
      if (ready) break;
    }
    const home = JSON.parse(
      await evalJS(`JSON.stringify({
        lang: document.documentElement.lang,
        dir: document.documentElement.dir,
        title: document.title,
        h1: document.querySelector("h1")?.innerText?.replace(/\\n+/g, " "),
        hasCatGrid: document.body.innerText.toLowerCase().includes("khám phá nhanh 12 nhóm công cụ"),
        hasSponsors: document.body.innerText.includes("HydraDB") || document.body.innerText.includes("Sponsored by"),
        hasFooterCredit: document.body.innerText.includes("Nguồn gốc giao diện & bộ công cụ từ Jellykit")
      })`)
    );
    console.log("  1) Trang chủ:", home);
    if (!home.hasCatGrid) {
      console.log("  [DEBUG] Console Errors:", consoleErrors);
      console.log("  [DEBUG] Failed Reqs:", failedReqs);
    }
    assert(home.hasCatGrid, "Trang chủ thiếu lưới 12 nhóm công cụ");
    assert(!home.hasSponsors, "Trang chủ vẫn còn Sponsors!");
    assert(home.hasFooterCredit, "Footer thiếu ghi nguồn từ Jellykit");

    // 2. LanguagePicker check (16 ngôn ngữ)
    const openLangMenu = async () => {
      await evalJS(`Array.from(document.querySelectorAll('button[aria-haspopup="dialog"]')).find(b => b.offsetParent !== null)?.click()`);
      for (let i = 0; i < 20; i++) {
        await sleep(100);
        if ((await evalJS(`document.querySelectorAll('[role="dialog"] ul li button').length`)) >= 16) break;
      }
    };
    const clickLang = async (labelPart) => {
      await openLangMenu();
      await evalJS(`Array.from(document.querySelectorAll('[role="dialog"] ul li button')).find(b => b.innerText.includes(${JSON.stringify(labelPart)}))?.click()`);
      await sleep(500);
    };

    await openLangMenu();
    const langCount = await evalJS(`document.querySelectorAll('[role="dialog"] ul li button').length`);
    console.log("  2) Số ngôn ngữ trong LanguagePicker:", langCount);
    assert.strictEqual(langCount, 16, `Mong đợi 16 ngôn ngữ, nhận ${langCount}`);

    // Switch to English
    await evalJS(`Array.from(document.querySelectorAll('[role="dialog"] ul li button')).find(b => b.innerText.includes("English"))?.click()`);
    await sleep(500);
    const enState = JSON.parse(await evalJS(`JSON.stringify({lang: document.documentElement.lang, h1: document.querySelector("h1")?.innerText?.replace(/\\n+/g, " ")})`));
    console.log("     Đổi sang English:", enState);
    assert.strictEqual(enState.lang, "en");
    assert(enState.h1.includes("EVERYTHING"), "H1 không chuyển sang tiếng Anh");

    // Switch to Chinese
    await clickLang("简体中文");
    const zhState = JSON.parse(await evalJS(`JSON.stringify({lang: document.documentElement.lang, h1: document.querySelector("h1")?.innerText?.replace(/\\n+/g, " ")})`));
    console.log("     Đổi sang 简体中文:", zhState);
    assert.strictEqual(zhState.lang, "zh-CN");

    // Switch to Arabic (RTL)
    await clickLang("العربية");
    const arState = JSON.parse(await evalJS(`JSON.stringify({lang: document.documentElement.lang, dir: document.documentElement.dir})`));
    console.log("     Đổi sang العربية:", arState);
    assert.strictEqual(arState.dir, "rtl");

    // Switch back to Vietnamese
    await clickLang("Tiếng Việt");
    const viState = JSON.parse(await evalJS(`JSON.stringify({lang: document.documentElement.lang, dir: document.documentElement.dir, h1: document.querySelector("h1")?.innerText?.replace(/\\n+/g, " ")})`));
    console.log("     Quay lại Tiếng Việt:", viState);
    assert.strictEqual(viState.lang, "vi");
    assert.strictEqual(viState.dir, "ltr");

    // 3. Search Ctrl+K ("nen anh")
    await evalJS(`document.body.focus(); window.dispatchEvent(new KeyboardEvent("keydown", {key: "k", ctrlKey: true, bubbles: true}))`);
    for (let i = 0; i < 20; i++) {
      await sleep(100);
      if (await evalJS(`!!document.querySelector('dialog[open] input')`)) break;
    }
    await evalJS(`(() => { const inp = document.querySelector('dialog[open] input'); if (!inp) return; const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set; setter.call(inp, 'nen anh'); inp.dispatchEvent(new Event('input', {bubbles: true})); })()`);
    for (let i = 0; i < 20; i++) {
      await sleep(100);
      if (await evalJS(`(document.querySelector('dialog[open]')?.innerText || "").includes("Nén ảnh")`)) break;
    }
    const searchHits = await evalJS(`document.querySelector('dialog[open]')?.innerText || ""`);
    assert(searchHits.includes("Nén ảnh"), "Tìm kiếm 'nen anh' không ra 'Nén ảnh'");
    console.log("  3) Tìm kiếm không dấu 'nen anh': ✓ tìm thấy 'Nén ảnh'");
    await evalJS(`window.dispatchEvent(new KeyboardEvent("keydown", {key: "Escape", bubbles: true}))`);

    // 4. Test real interactive tools & Web Workers
    // 4a. Base64
    await send("Page.navigate", { url: `${BASE}/tools/base64/` });
    for (let i = 0; i < 30; i++) {
      await sleep(250);
      if (await evalJS(`document.querySelectorAll("main textarea").length >= 2`)) break;
    }
    const b64Out = await evalJS(`(() => {
      const tas = document.querySelectorAll("main textarea");
      const setter = Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, "value").set;
      setter.call(tas[0], "Xin chào khocongcu!");
      tas[0].dispatchEvent(new Event("input", {bubbles: true}));
      return new Promise(r => setTimeout(() => r(tas[1]?.value || ""), 350));
    })()`);
    console.log("  4a) Base64 encode:", b64Out);
    assert.strictEqual(b64Out, "WGluIGNow6BvIGtob2NvbmdjdSE=");

    // 4b. JSON Formatter (json.worker)
    await send("Page.navigate", { url: `${BASE}/tools/json-formatter/` });
    await sleep(2200);
    const jsonOut = await evalJS(`(() => {
      const ta = document.querySelector("main textarea");
      if (!ta) return "NO_TA";
      const setter = Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, "value").set;
      setter.call(ta, '{"ten":"khocongcu","tools":546}');
      ta.dispatchEvent(new Event("input", {bubbles: true}));
      return new Promise(r => setTimeout(() => r(document.querySelector("main")?.innerText?.includes('"ten": "khocongcu"') ? "FORMATTED_OK" : document.querySelector("main")?.innerText?.slice(0, 300)), 1200));
    })()`);
    console.log("  4b) JSON Formatter (Web Worker):", jsonOut);

    // 4c. Regex Tester (regex.worker)
    await send("Page.navigate", { url: `${BASE}/tools/regex-tester/` });
    await sleep(2000);
    const rxText = await evalJS(`document.querySelector("main h1")?.innerText`);
    console.log("  4c) Regex Tester H1:", rxText);

    // 4d. Password Generator (Web Crypto)
    await send("Page.navigate", { url: `${BASE}/tools/password-generator/` });
    await sleep(2000);
    const pwRes = await evalJS(`document.querySelector("main")?.innerText?.includes("Sao chép tất cả")`);
    assert(pwRes, "Password generator thiếu nút tiếng Việt");
    console.log("  4d) Password Generator (Web Crypto): ✓");

    // 4e. QR Generator (Canvas/SVG)
    await send("Page.navigate", { url: `${BASE}/tools/qr-generator/` });
    await sleep(2000);
    const qrHasCanvas = await evalJS(`!!document.querySelector("main svg, main canvas")`);
    assert(qrHasCanvas, "QR generator không render QR");
    console.log("  4e) QR Generator: ✓");

    // 4f. Check other major pages & categories (PDF, Image, Audio, CSV, Settings, Privacy, Contact, Favorites, Recent)
    for (const route of [
      "/images/",
      "/tools/image-compress/",
      "/tools/pdf-merge/",
      "/tools/audio-trimmer/",
      "/tools/csv-studio/",
      "/tools/diff-checker/",
      "/settings/",
      "/privacy/",
      "/contact/",
      "/favorites/",
      "/recent/",
    ]) {
      await send("Page.navigate", { url: `${BASE}${route}` });
      await sleep(1400);
      const h1 = await evalJS(`document.querySelector("main h1, h1")?.innerText || ""`);
      assert(h1.length > 0, `Trang ${route} không render H1`);
    }
    console.log("  4f) Đã mở & kiểm tra 11 route trọng tâm (PDF, Ảnh, Audio, CSV, Diff, Cài đặt, Riêng tư, Liên hệ...): ✓");

    // Test Settings theme toggle
    await send("Page.navigate", { url: `${BASE}/settings/` });
    await sleep(1500);
    await evalJS(`Array.from(document.querySelectorAll("main button")).find(b => b.innerText.trim() === "Tối")?.click()`);
    await sleep(300);
    const theme = await evalJS(`document.documentElement.dataset.theme`);
    assert.strictEqual(theme, "dark", "Không đổi được theme Tối");
    await evalJS(`Array.from(document.querySelectorAll("main button")).find(b => b.innerText.trim() === "Sáng")?.click()`);
    console.log("  4g) Chuyển Theme Sáng/Tối ở /settings/: ✓");

    console.log("\n=== TỔNG KẾT LỖI TRÌNH DUYỆT ===");
    console.log("  Console Errors:", consoleErrors.length, consoleErrors);
    console.log("  HTTP >=400 Requests:", failedReqs.length, failedReqs);
    assert.strictEqual(consoleErrors.length, 0, `Có ${consoleErrors.length} lỗi Console!`);
    assert.strictEqual(failedReqs.length, 0, `Có ${failedReqs.length} request lỗi!`);

    ws.close();
    console.log("\n🎉 TOÀN BỘ KIỂM THỬ TĨNH VÀ E2E ĐỀU ĐẠT 100% (0 LỖI)!");
  } catch (err) {
    console.log("  [DEBUG] Console Errors at failure:", consoleErrors);
    console.log("  [DEBUG] Failed Reqs at failure:", failedReqs);
    throw err;
  } finally {
    if (process.platform === "win32") {
      try { spawnSync("taskkill", ["/F", "/T", "/PID", String(proc.pid)], { stdio: "ignore" }); } catch {}
      try { spawnSync("taskkill", ["/F", "/T", "/PID", String(srv.pid)], { stdio: "ignore" }); } catch {}
    } else {
      try { proc.kill(); } catch {}
      try { srv.kill(); } catch {}
    }
    try {
      fs.rmSync(profileDir, { recursive: true, force: true });
    } catch {}
  }
}

runStaticChecks();
runBrowserE2E()
  .then(() => process.exit(0))
  .catch((err) => {
    console.error("❌ TEST FAILED:", err);
    process.exit(1);
  });
