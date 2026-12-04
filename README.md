# khocongcu — Kho Công Cụ Trực Tuyến (546 Công Cụ · 16 Ngôn Ngữ)

**khocongcu** là bộ **546 công cụ trực tuyến miễn phí** xử lý **hình ảnh, PDF, dữ liệu (CSV/JSON), lập trình, văn bản, thiết kế, tệp tin, âm thanh & video, bảo mật và tiện ích hằng ngày** — chạy **100% cục bộ ngay trên trình duyệt**, không cần tài khoản, không quảng cáo, không tracker và không tải tệp lên máy chủ.

🔗 **Truy cập trực tiếp:** [https://thanhlampro1012.github.io/kho-cong-cu/](https://thanhlampro1012.github.io/kho-cong-cu/)

---

## Điểm nổi bật

- **100% xử lý cục bộ trên trình duyệt:** Đọc và xử lý trực tiếp bằng JavaScript, WebAssembly, Canvas, Web Crypto và Web Workers ngay trên thiết bị của bạn.
- **Đa ngôn ngữ tức thì (16 ngôn ngữ):** Mặc định **Tiếng Việt**, hỗ trợ chuyển đổi ngay trong thanh bên (`LanguagePicker`) mà không tải lại trang:
  - `vi` Tiếng Việt (mặc định) · `en` English · `zh` 简体中文 · `ja` 日本語 · `es` Español · `fr` Français · `de` Deutsch · `hi` हिन्दी · `pt` Português · `ru` Русский · `te` తెలుగు · `ta` தமிழ் · `pl` Polski · `nl` Nederlands · `kn` ಕನ್ನಡ · `ar` العربية (hỗ trợ bố cục RTL).
- **Tìm kiếm thông minh (`Ctrl + K` / `⌘ + K`):** Tìm kiếm công cụ nhanh theo cả tiếng Việt có dấu, không dấu và tiếng Anh.
- **Gọn nhẹ & Riêng tư:** Đã gỡ toàn bộ Sponsors, quảng cáo và mã theo dõi bên thứ ba; giữ nguyên đầy đủ 546 công cụ cùng đầy đủ **140 PDF.js CMaps**, Worker, WASM và Standard Fonts để xử lý chuẩn cả tài liệu PDF tiếng Việt/CJK.

---

## Cấu trúc mã nguồn & tệp tin

Vì trang được xuất bản dạng tĩnh (Static Export) cho GitHub Pages nên các file `.html` ở thư mục gốc và `_next/static/chunks/` là bản đóng gói đã nén. Toàn bộ dữ liệu nguồn dễ đọc và công cụ build/test nằm trong `src/` và `scripts/`:

| Đường dẫn | Chức năng |
| --- | --- |
| `src/config.json` | Cấu hình thương hiệu (`khocongcu`), repo GitHub, `basePath` (`/kho-cong-cu`) và danh sách 16 ngôn ngữ |
| `src/i18n/vi_tools.json` | Bản dịch Tiếng Việt cho toàn bộ **546 công cụ** (`name`, `description`, `action`) |
| `src/i18n/vi_ui.json` | Từ điển hơn **680 chuỗi giao diện** bên trong các công cụ & trang tĩnh |
| `src/i18n/vi_categories.json` | Tên, tiêu đề, mô tả **12 nhóm danh mục** và nhãn định dạng tệp (`file_kinds`) |
| `src/i18n/vi_static.json` | Bảng ánh xạ thay thế cho các khối HTML tĩnh (FAQ, hướng dẫn, trang Riêng tư/Cài đặt/Liên hệ) |
| `src/i18n/ui_locales.json` | Toàn bộ chuỗi giao diện dùng chung cho **16 ngôn ngữ** |
| `src/i18n/upstream_catalog_i18n.json` | Dữ liệu danh mục & 546 công cụ cho tiếng Anh cùng 14 ngôn ngữ gốc |
| `scripts/build.py` | Đóng gói lại core JS chunks và đồng bộ **565 trang HTML + 564 payload RSC `.txt`** |
| `scripts/dev_server.py` | Máy chủ HTTP cục bộ mô phỏng đúng đường dẫn `/kho-cong-cu/` và chuẩn MIME `.bcmap`/`.wasm` |
| `scripts/test_e2e.mjs` | Bộ kiểm thử tự động toàn diện (cú pháp 250 chunk JS, chuẩn độ dài RSC, Chrome CDP E2E) |
| `vendor/pdfjs/` | Tài nguyên PDF.js (`pdf.worker.min.js`, `wasm/`, `standard_fonts/`, `iccs/`, 140 `cmaps/`) |

---

## Chạy cục bộ & phát triển (PowerShell trên Windows)

1. **Khởi động máy chủ cục bộ mô phỏng `/kho-cong-cu/`:**

```powershell
python scripts/dev_server.py
```

Sau đó mở trình duyệt tại `http://127.0.0.1:8080/kho-cong-cu/`. (Có thể truyền cổng khác, ví dụ `python scripts/dev_server.py 3000`.)

2. **Đóng gói lại sau khi chỉnh sửa bản dịch trong `src/i18n/`:**

```powershell
python scripts/build.py
```

3. **Chạy bộ kiểm thử tự động (Static + Chrome CDP E2E):**

```powershell
node scripts/test_e2e.mjs
```

---

## Ghi nguồn (Credits)

- Phiên bản **khocongcu** được tuỳ biến, Việt hóa đầy đủ và bảo trì bởi [@thanhlampro1012](https://github.com/thanhlampro1012).
- Giao diện gốc và nền tảng bộ công cụ dựa trên [Jellykit](https://jellykit.site/).
