# -*- coding: utf-8 -*-
r"""
Trình đóng gói & đồng bộ hóa toàn bộ trang khocongcu từ dữ liệu nguồn trong src/.
Tính năng chính:
  - Tạo lại toàn bộ bundle đa ngôn ngữ (16 ngôn ngữ, Tiếng Việt mặc định) cho các core chunks.
  - Khôi phục LanguagePicker chuyển ngôn ngữ tức thì không tải lại trang.
  - Gỡ sạch Sponsors, quảng cáo và tracker của site gốc; giữ ghi nguồn từ Jellykit.
  - Đồng bộ hóa 565 trang HTML & 564 luồng RSC (.txt) khớp 100% với bản render Tiếng Việt
    để không xảy ra lỗi React Hydration (#418) và hoạt động chuẩn trên subpath `/kho-cong-cu/`.

Chạy từ thư mục gốc `d:\jellykit`:
    python scripts/build.py
"""
import os
import re
import json
import html as html_lib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC_DIR = os.path.join(ROOT, "src")
CHUNKS_DIR = os.path.join(ROOT, "_next", "static", "chunks")


def load_json(rel_path: str):
    with open(os.path.join(SRC_DIR, rel_path), "r", encoding="utf-8") as f:
        return json.load(f)


def must_replace(text: str, old: str, new: str, label: str) -> str:
    if old not in text:
        raise RuntimeError(f"[BUILD ERROR] Không tìm thấy đoạn '{label}': {old[:160]!r}")
    return text.replace(old, new, 1)


def strip_vi_accents(s: str) -> str:
    import unicodedata
    s = s.lower().replace("đ", "d")
    return "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))


def build_vi_regex_js() -> str:
    return r"""
  [/^All (\d+) →$/, "Tất cả $1 →"],
  [/^All (\d+) favorites →$/, "Tất cả $1 yêu thích →"],
  [/^All (\d+) (.+) tools$/, "Tất cả $1 công cụ $2"],
  [/^All (\d+)$/, "Tất cả $1"],
  [/^All (.+) tools$/, "Tất cả công cụ $1"],
  [/^Browse (\d+) tools$/, "Khám phá $1 công cụ"],
  [/^Filter (\d+) tools$/, "Lọc trong $1 công cụ"],
  [/^Filter (.+) tools$/, "Lọc công cụ $1"],
  [/^No tools match [“"](.+)[”"]$/, "Không tìm thấy công cụ khớp “$1”"],
  [/^Also in (.+)$/, "Cũng thuộc nhóm $1"],
  [/^(\d+) tools$/, "$1 công cụ"],
  [/^(\d+) files?$/, "$1 tệp"],
  [/^(\d+) images?$/, "$1 ảnh"],
  [/^(\d+) pages?$/, "$1 trang"],
  [/^(\d+) words?$/, "$1 từ"],
  [/^(\d+) characters?$/, "$1 ký tự"],
  [/^(\d+) lines?$/, "$1 dòng"],
  [/^(\d+) items?$/, "$1 mục"],
  [/^(\d+) results?$/, "$1 kết quả"],
  [/^(\d+) selected$/, "Đã chọn $1"],
  [/^Page (\d+) of (\d+)$/, "Trang $1 / $2"],
  [/^Saved (\d+(?:\.\d+)?%)$/, "Tiết kiệm $1"],
  [/^−(\d+(?:\.\d+)?%)$/, "Giảm $1"],
  [/^Download (.+)$/, "Tải xuống $1"],
  [/^Export (.+)$/, "Xuất $1"],
  [/^Copy (.+)$/, "Sao chép $1"],
  [/^Drop (?:a |an )?(.+) here$/i, "Kéo thả $1 vào đây"],
  [/^Drop (?:a |an )?(.+)$/i, "Kéo thả $1"],
  [/^How to use (.+)$/, "Cách sử dụng $1"],
  [/^(.+) total$/, "Tổng $1"],
  [/^Collapse (.+)$/, "Thu gọn $1"],
  [/^Expand (.+)$/, "Mở rộng $1"]
""".strip()


def js_obj_from_dict(d: dict) -> str:
    parts = []
    for k, v in d.items():
        parts.append(f"{k}:{json.dumps(v, ensure_ascii=False)}")
    return "{" + ",".join(parts) + "}"


def build_dynamic_i18n_replacements(ui_locales: dict) -> dict:
    """
    Tạo bảng ánh xạ từ biểu thức `{en:...}` hiện có sang biểu thức đầy đủ 16 ngôn ngữ.
    """
    static_entries = ui_locales["static_entries"]
    dyn_raw = ui_locales["dynamic_raw"]

    # Map từ giá trị tiếng Việt -> object 16 ngôn ngữ
    vi_to_16 = {}
    for en_val, loc_dict in static_entries.items():
        vi_val = loc_dict["vi"]
        js_str = js_obj_from_dict(loc_dict)
        vi_to_16['{en:' + json.dumps(vi_val, ensure_ascii=False) + '}'] = js_str
        vi_to_16['{en:' + json.dumps(en_val, ensure_ascii=False) + '}'] = js_str

    # Hàm tiện ích chuyển đổi một biểu thức `dynamic_raw` từ tên biến upstream sang tên biến local + thêm `vi`
    def make_dyn(up_key: str, vi_expr: str, var_swaps=()):
        raw = dyn_raw[up_key]
        for old_v, new_v in var_swaps:
            raw = raw.replace(old_v, new_v)
        raw = raw.replace("Jellykit", "khocongcu")
        assert raw.startswith("{en:")
        return "{vi:" + vi_expr + "," + raw[1:]

    dyn_map = {
        # 00r6jazg453gg.js
        '{en:`${e.name} \\xb7 ${p} công cụ`}': make_dyn('{en:`${e.name} \\xb7 ${p} tools`', '`${e.name} \\xb7 ${p} công cụ`'),
        '{en:`${c?"Thu gọn":"Mở rộng"} ${e.name}`}': make_dyn('{en:`${c?"Collapse":"Expand"} ${e.name}`', '`${c?"Thu gọn":"Mở rộng"} ${e.name}`'),
        '{en:`Tất cả ${p} →`}': make_dyn('{en:`All ${p} →`', '`Tất cả ${p} →`'),

        # 0_lvf6fjktcy0.js
        '{en:`${e.files.length} tệp`}': make_dyn('{en:`${e.files.length} files`', '`${e.files.length} tệp`'),
        '{en:`Tổng ${(0,C.formatBytes)(l)}`}': make_dyn('{en:`${(0,P.formatBytes)(l)} total`', '`Tổng ${(0,C.formatBytes)(l)}`', [('P.formatBytes', 'C.formatBytes')]),
        '{en:`Tất cả ${d} công cụ ${o.name}`}': make_dyn('{en:`All ${d} ${o.name} tools`', '`Tất cả ${d} công cụ ${o.name}`'),
        '{en:`Tất cả ${(0,z.categoryCount)(e)} công cụ ${n.name}`}': make_dyn('{en:`All ${(0,w.categoryCount)(e)} ${n.name} tools`', '`Tất cả ${(0,z.categoryCount)(e)} công cụ ${n.name}`', [('w.categoryCount', 'z.categoryCount')]),
        '{en:`Cũng trong nhóm ${d}`}': make_dyn('{en:`Also in ${(0,N.getCategory)(e).name}`', '`Cũng trong nhóm ${d}`', [('(0,N.getCategory)(e).name', 'd')]),
        '{en:`Tất cả ${(0,z.categoryCount)(e)}`}': make_dyn('{en:`All ${(0,w.categoryCount)(e)}`', '`Tất cả ${(0,z.categoryCount)(e)}`', [('w.categoryCount', 'z.categoryCount')]),
        '{en:`Khám phá ${(0,z.allTools)().length} công cụ`}': make_dyn('{en:`Browse ${(0,w.allTools)().length} tools`', '`Khám phá ${(0,z.allTools)().length} công cụ`', [('w.allTools', 'z.allTools')]),
        '{en:`${y.APP_NAME}: bộ 540+ công cụ trực tuyến xử lý ảnh, PDF, dữ liệu & lập trình`}': make_dyn('{en:`${z.APP_NAME}: the local toolbox for images, PDFs, data and code`', '`${y.APP_NAME}: bộ 540+ công cụ trực tuyến xử lý ảnh, PDF, dữ liệu & lập trình`', [('z.APP_NAME', 'y.APP_NAME')]),
        '{en:y.TOTAL_USERS_LABEL}': js_obj_from_dict(static_entries["540+ free tools"]),
        '{en:`Tất cả ${u.length} yêu thích →`}': make_dyn('{en:`All ${f.length} favorites →`', '`Tất cả ${u.length} yêu thích →`', [('f.length', 'u.length')]),

        # 2t1xmv-t1_k2-.js
        '{en:`${y.length} công cụ`}': make_dyn('{en:`${y.length} tools`', '`${y.length} công cụ`'),
        '{en:`Tất cả công cụ ${z.name}`}': make_dyn('{en:`All ${z.name} tools`', '`Tất cả công cụ ${z.name}`'),
        '{en:`Lọc trong ${y.length} công cụ`}': make_dyn('{en:`Filter ${y.length} tools`', '`Lọc trong ${y.length} công cụ`'),
        '{en:`Lọc công cụ ${z.name}`}': make_dyn('{en:`Filter ${z.name} tools`', '`Lọc công cụ ${z.name}`'),
        '{en:`Không có công cụ khớp “${C}”`}': make_dyn('{en:`No tools match “${C}”`', '`Không có công cụ khớp “${C}”`'),

        # 3zmf3qoys3kun.js
        '{en:`Tất cả công cụ ${c.name}`}': make_dyn('{en:`All ${z.name} tools`', '`Tất cả công cụ ${c.name}`', [('z.name', 'c.name')]),
    }
    vi_to_16.update(dyn_map)
    return vi_to_16


def replace_i18n_objects(code: str, vi_to_16: dict) -> str:
    """Thay thế các object `{en:...}` thành bản 16 ngôn ngữ `{vi:...,en:...,zh:...,ar:...}` một cách an toàn và idempotent."""
    out = []
    idx = 0
    while idx < len(code):
        p_en = code.find("{en:", idx)
        p_vi = code.find("{vi:", idx)
        candidates = [p for p in (p_en, p_vi) if p != -1]
        if not candidates:
            out.append(code[idx:])
            break
        p = min(candidates)
        out.append(code[idx:p])
        depth = 0
        in_str = None
        esc = False
        q = p
        while q < len(code):
            ch = code[q]
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif in_str:
                if ch == in_str:
                    in_str = None
            elif ch in ('"', "'", "`"):
                in_str = ch
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    q += 1
                    break
            q += 1
        obj_str = code[p:q]
        if obj_str in vi_to_16:
            out.append(vi_to_16[obj_str])
        else:
            out.append(obj_str.replace("Jellykit", "khocongcu"))
        idx = q
    return "".join(out)


def patch_core_chunks(cfg: dict, vi_tools: dict, vi_ui: dict, vi_cats_data: dict, upstream_i18n: dict, ui_locales: dict):
    vi_to_16 = build_dynamic_i18n_replacements(ui_locales)
    base_path = cfg["basePath"]
    github_repo = cfg["githubRepo"]
    static_ui = ui_locales["static_entries"]

    # ------------------------------------------------------------------
    # 1. turbopack-1cjz8nyjp9_8g.js (basePath cho dynamic chunk loader)
    # ------------------------------------------------------------------
    p_tb = os.path.join(CHUNKS_DIR, "turbopack-1cjz8nyjp9_8g.js")
    tb = open(p_tb, encoding="utf-8").read()
    if "(globalThis.__BASE_PATH__||\"\")+\"/_next/\"" not in tb:
        tb = must_replace(
            tb,
            'typeof TURBOPACK_CHUNK_BASE_PATH?TURBOPACK_CHUNK_BASE_PATH:"/_next/"',
            'typeof TURBOPACK_CHUNK_BASE_PATH?TURBOPACK_CHUNK_BASE_PATH:(globalThis.__BASE_PATH__||"")+"/_next/"',
            "turbopack basePath",
        )
        open(p_tb, "w", encoding="utf-8").write(tb)

    # ------------------------------------------------------------------
    # 2. 3qyj6223gkpvi.js (Next.js router basePath & vô hiệu _tree prefetch)
    # ------------------------------------------------------------------
    p_rq = os.path.join(CHUNKS_DIR, "3qyj6223gkpvi.js")
    rq = open(p_rq, encoding="utf-8").read()
    if 'async function eg(e,t,r){let n=t.pathname,' in rq:
        rq = must_replace(
            rq,
            'async function eg(e,t,r){let n=t.pathname,',
            'async function eg(e,t,r){return ef(e,Date.now()+864e5),null;let n=t.pathname,',
            "disable _tree prefetch",
        )
    open(p_rq, "w", encoding="utf-8").write(rq)

    # ------------------------------------------------------------------
    # 3. 0orbntuk79rbk.js (React jsx-runtime: dịch UI tool chỉ khi đang ở chế độ Tiếng Việt)
    # ------------------------------------------------------------------
    p_jsx = os.path.join(CHUNKS_DIR, "0orbntuk79rbk.js")
    jsx = open(p_jsx, encoding="utf-8").read()
    i_start = jsx.index("184957,")
    i_end = jsx.index(",486374,")
    vi_ui_json = json.dumps(vi_ui, ensure_ascii=False, separators=(",", ":"))
    vi_rx_js = build_vi_regex_js()
    new_184957 = (
        '184957,(e,t,r)=>{"use strict";'
        f'var __viMap={vi_ui_json},__viRx=[{vi_rx_js}];'
        'function __viStr(s){'
        'if((globalThis.__KHOCONGCU_LANG__||"vi")!=="vi")return s;'
        'if("string"!=typeof s||s.length<2||s.length>360)return s;'
        'var m=s.match(/^(\\s*)([\\s\\S]*?)(\\s*)$/);if(!m)return s;'
        'var core=m[2];if(!core)return s;'
        'var hit=__viMap[core];if(void 0!==hit)return m[1]+hit+m[3];'
        'for(var i=0;i<__viRx.length;i++){var rx=__viRx[i];if(rx[0].test(core))return m[1]+core.replace(rx[0],rx[1])+m[3]}'
        'return s}'
        'globalThis.__viT=__viStr;'
        'var __skipTag={code:1,pre:1,textarea:1,script:1,style:1,kbd:1,svg:1,path:1,circle:1,rect:1,line:1,polyline:1,polygon:1};'
        'var __frag=Symbol.for("react.fragment");'
        'var n=Symbol.for("react.transitional.element");'
        'function o(e,t,r){var o=null,copied=!1;'
        'if(void 0!==r&&(o=""+r),void 0!==t.key&&(o=""+t.key),"key"in t){copied=!0;for(var u in r={},t)"key"!==u&&(r[u]=t[u])}else r=t;'
        'var isEl="string"==typeof e&&!__skipTag[e],isFr=e===__frag;'
        'if((isEl||isFr)&&r){'
        'var chg=!1,cp=function(){if(!copied){var c={};for(var k in r)c[k]=r[k];r=c;copied=!0}};'
        'if(isEl){for(var ai=0,at=["placeholder","title","aria-label"];ai<3;ai++){var ak=at[ai];if("string"==typeof r[ak]){var nv=__viStr(r[ak]);if(nv!==r[ak]){cp();r[ak]=nv;chg=!0}}}}'
        'var ch=r.children;'
        'if("string"==typeof ch){var nc=__viStr(ch);if(nc!==ch){cp();r.children=nc;chg=!0}}'
        'else if(Array.isArray(ch)){var arr=null;for(var ci=0;ci<ch.length;ci++){if("string"==typeof ch[ci]){var nci=__viStr(ch[ci]);if(nci!==ch[ci]){if(!arr)arr=ch.slice();arr[ci]=nci}}}if(arr){cp();r.children=arr;chg=!0}}'
        'if(chg&&isEl){r.suppressHydrationWarning=!0}'
        '}'
        'return{$$typeof:n,type:e,key:o,ref:void 0!==(t=r.ref)?t:null,props:r}}'
        'r.Fragment=Symbol.for("react.fragment"),r.jsx=o,r.jsxs=o}'
    )
    jsx = jsx[:i_start] + new_184957 + jsx[i_end:]
    open(p_jsx, "w", encoding="utf-8").write(jsx)

    # ------------------------------------------------------------------
    # 4. 1eqr9nlsnsb4l.js (Catalog: giữ bản tiếng Anh chuẩn + gắn từ khóa & viAction cho tìm kiếm)
    # ------------------------------------------------------------------
    p_cat = os.path.join(CHUNKS_DIR, "1eqr9nlsnsb4l.js")
    cat_js = open(p_cat, encoding="utf-8").read()
    en_cats = upstream_i18n["en_categories"]
    for cid, ec in en_cats.items():
        pat = re.compile(r'\{id:"' + re.escape(cid) + r'",name:"[^"]*",title:"[^"]*",description:"[^"]*"')
        if not pat.search(cat_js):
            raise RuntimeError(f"Không tìm thấy danh mục {cid} trong 1eqr9nlsnsb4l.js")
        rep = (
            f'{{id:"{cid}",name:{json.dumps(ec["name"], ensure_ascii=False)},'
            f'title:{json.dumps(ec["title"], ensure_ascii=False)},'
            f'description:{json.dumps(ec["description"], ensure_ascii=False)}'
        )
        cat_js = pat.sub(lambda _: rep, cat_js, count=1)

    en_tools_map = upstream_i18n["en_tools"]
    sync_catalog_payload = {}
    for tid, vt in vi_tools.items():
        et = en_tools_map.get(tid, {})
        vi_name = vt["name"]
        vi_ascii = strip_vi_accents(vi_name)
        sync_catalog_payload[tid] = [
            et.get("name", vi_name),
            et.get("description", vt["description"]),
            et.get("action") or "",
            vi_name,
            vi_ascii,
            vt.get("action") or "",
        ]
    os_start = cat_js.index(",oS=")
    os_end = cat_js.index(";function oP(e)")
    sync_json = json.dumps(sync_catalog_payload, ensure_ascii=False, separators=(",", ":"))
    new_os = (
        f',oS=(()=>{{"use strict";const __cat={sync_json};'
        'for(const t of oC){const d=__cat[t.id];if(d){'
        't.name=d[0];t.description=d[1];if(d[2])t.action=d[2];'
        't.viAction=d[5]||"";'
        't.keywords=[...(t.keywords||[]),d[3],d[4]];'
        '}}'
        'return new Map(oC.map(e=>[e.id,e]))})()'
    )
    cat_js = cat_js[:os_start] + new_os + cat_js[os_end:]
    open(p_cat, "w", encoding="utf-8").write(cat_js)

    # ------------------------------------------------------------------
    # 5. 3wm9acgddr3io.js (Bảng dịch 16 ngôn ngữ + Reactive Locale Store)
    # ------------------------------------------------------------------
    p_3w = os.path.join(CHUNKS_DIR, "3wm9acgddr3io.js")
    c3w = open(p_3w, encoding="utf-8").read()

    # Build category dictionary for vi + 14 upstream langs
    cat_i18n = {"vi": vi_cats_data["categories"]}
    for lc, cdict in upstream_i18n["lang_categories"].items():
        cat_i18n[lc] = cdict

    # Build tool dictionary for vi + 14 upstream langs
    tool_i18n = {
        "vi": {tid: [vt["name"], vt["description"], vt.get("action") or ""] for tid, vt in vi_tools.items()}
    }
    for lc, tdict in upstream_i18n["lang_tools"].items():
        tool_i18n[lc] = tdict

    i1 = c3w.index("868068,e=>{")
    i2 = c3w.index(",817405,e=>{")
    new_868068 = (
        '868068,e=>{"use strict";'
        f'let a={json.dumps(cat_i18n, ensure_ascii=False, separators=(",", ":"))},'
        f'r={json.dumps(tool_i18n, ensure_ascii=False, separators=(",", ":"))};'
        'e.s(["categoryText",0,function(e,t="vi"){return"en"===t?{name:e.name,title:e.title,description:e.description}:(a[t]?.[e.id]??a.vi[e.id])},'
        '"toolText",0,function(e,a="vi"){let n="en"===a?void 0:r[a]?.[e.id];return{name:n?.[0]??e.name,description:n?.[1]??e.description,action:"vi"===a?(n?.[2]||e.action):e.action}}],868068)}'
    )

    i3 = c3w.index(",502386,805847,e=>{")
    locales_json = json.dumps(cfg["locales"], ensure_ascii=False, separators=(",", ":"))
    new_817405 = (
        ',817405,e=>{"use strict";'
        f'let r={locales_json},n=new Set,c="vi";'
        'function t(e){return r.find(a=>a.code===e)??r[0]}'
        'function g(){return c}'
        'function s(e){let i=t(e);c=i.code;globalThis.__KHOCONGCU_LANG__=c;'
        'if("u">typeof document){document.documentElement.lang=i.htmlLang;document.documentElement.dir=i.dir}'
        'try{localStorage.setItem("khocongcu-lang",c)}catch{}'
        'n.forEach(fn=>fn())}'
        'function sub(fn){n.add(fn);return()=>n.delete(fn)}'
        'globalThis.__KHOCONGCU_LANG__="vi";'
        'e.s(["LOCALES",0,r,"getLocale",0,g,"setLocale",0,s,"subscribeLocale",0,sub,'
        '"localeInfo",0,t,"localeOf",0,g,"stripLocale",0,e=>e,"switchLocaleHref",0,e=>e,"withLocale",0,e=>e])}'
    )

    i4 = c3w.index(",608340,e=>{")
    new_502386 = (
        ',502386,805847,e=>{"use strict";'
        'var a=e.i(232458),r=e.i(868068),t=e.i(817405);'
        'function o(){let e=(0,a.useSyncExternalStore)(t.subscribeLocale,t.getLocale,()=>"vi");'
        '(0,a.useEffect)(()=>{try{let s=localStorage.getItem("khocongcu-lang");if(s&&s!==t.getLocale()&&t.LOCALES.some(x=>x.code===s))t.setLocale(s)}catch{}},[]);'
        'return e}'
        'e.s(["useLocale",0,o],805847),'
        'e.s(["useCategoryText",0,function(){let e=o();return(0,a.useCallback)(a=>(0,r.categoryText)(a,e),[e])},'
        '"useHref",0,function(){return(0,a.useCallback)(a=>(0,t.withLocale)(a),[ ])},'
        '"useT",0,function(){let e=o();return(0,a.useCallback)(a=>a[e]??a.vi??a.en,[e])},'
        '"useToolText",0,function(){let e=o();return(0,a.useCallback)(a=>(0,r.toolText)(a,e),[e])}],502386)}'
    )
    c3w = c3w[:i1] + new_868068 + new_817405 + new_502386 + c3w[i4:]
    c3w = replace_i18n_objects(c3w, vi_to_16)
    open(p_3w, "w", encoding="utf-8").write(c3w)

    # ------------------------------------------------------------------
    # 6. 00r6jazg453gg.js (Branding, Sidebar, LanguagePicker 16 ngôn ngữ)
    # ------------------------------------------------------------------
    p_00 = os.path.join(CHUNKS_DIR, "00r6jazg453gg.js")
    c00 = open(p_00, encoding="utf-8").read()

    m1 = c00.index("519441,e=>{")
    m2 = c00.index(",793877,e=>{")
    new_519441 = (
        '519441,e=>{"use strict";e.i(666860);'
        f'let a="{github_repo}/issues";'
        'e.s(["APP_NAME",0,"khocongcu","AUTHOR_NAME",0,"thanhlampro1012","CONTACT_EMAIL",0,"thanhlampro1012 (GitHub)",'
        '"POWERED_BY",0,{name:"",tagline:"",url:"",logo:""},"SPONSORS",0,[],'
        f'"SUPPORT_URL",0,"{github_repo}","TOTAL_USERS_LABEL",0,"540+ công cụ miễn phí",'
        f'"X_HANDLE",0,"kho-cong-cu","X_URL",0,"{github_repo}","mailto",0,()=>"{github_repo}/issues"])}}'
    )

    m3 = c00.index(",940175,e=>{")
    lang_label_map = js_obj_from_dict(static_ui["Language"])
    new_793877 = (
        ',793877,e=>{"use strict";'
        'var a=e.i(486374),r=e.i(232458),s=e.i(837001),i=e.i(709948),n=e.i(49340),o=e.i(544294),l=e.i(945060),d=e.i(817405),u=e.i(805847);'
        f'let c={lang_label_map};'
        'e.s(["LanguagePicker",0,function({className:e}){'
        'let p=(0,u.useLocale)(),x=(0,d.localeInfo)(p),[k,sk]=(0,r.useState)(0),[m,sm]=(0,r.useState)(!1);(0,r.useEffect)(()=>sm(!0),[]);if(!m)return null;'
        'return(0,a.jsxs)(o.Popover,{label:c[p]??c.vi,className:"!w-56 !p-1.5",trigger:({open:r,toggle:t,id:s})=>(0,a.jsxs)("button",{'
        'type:"button",onClick:t,"aria-expanded":r,"aria-controls":s,"aria-haspopup":"dialog",'
        'className:(0,l.cn)("inline-flex h-8 shrink-0 items-center gap-1.5 rounded-md border-2 whitespace-nowrap border-[var(--ink)] px-2 font-mono text-[11px] font-black shadow-[2px_2px_0_var(--shadow-color)]",r?"bg-[var(--ink)] text-[var(--paper)]":"bg-[var(--surface)] hover:bg-[var(--hover)]",e),'
        'children:[(0,a.jsx)(n.Languages,{className:"size-3.5",strokeWidth:2.5,"aria-hidden":!0}),'
        '(0,a.jsxs)("span",{className:"sr-only",children:[c[p]??c.vi,": "]}),'
        '(0,a.jsx)("span",{lang:x.htmlLang,children:x.short}),'
        '(0,a.jsx)(i.ChevronDown,{className:(0,l.cn)("size-3.5 transition-transform",r&&"rotate-180"),strokeWidth:2.75,"aria-hidden":!0})]}),'
        'children:[(0,a.jsx)("p",{className:"label px-2 pt-1 pb-1.5",children:c[p]??c.vi}),'
        '(0,a.jsx)("ul",{className:"flex max-h-80 flex-col gap-0.5 overflow-y-auto",children:d.LOCALES.map(e=>{let t=e.code===p;return(0,a.jsx)("li",{children:'
        '(0,a.jsxs)("button",{type:"button",onClick:()=>{d.setLocale(e.code);sk(v=>v+1)},lang:e.htmlLang,"aria-current":t?"true":void 0,'
        'className:(0,l.cn)("flex w-full items-center gap-2 rounded-md border-2 px-2 py-1.5 text-start text-[14px] font-bold",t?"border-[var(--ink)] bg-[var(--ink)] text-[var(--paper)]":"border-transparent hover:border-[var(--ink)] hover:bg-[var(--surface-2)]"),'
        'children:[(0,a.jsx)("span",{className:"flex-1",children:e.label}),t?(0,a.jsx)(s.Check,{className:"size-4",strokeWidth:3,"aria-hidden":!0}):(0,a.jsx)("span",{className:"font-mono text-[10px] font-black text-[var(--ink-3)] uppercase",children:e.code})]})},e.code)})})]},k)}])}'
    )

    m4 = c00.index(",532593,e=>{")
    fk_json = json.dumps(vi_cats_data["file_kinds"], ensure_ascii=False)
    new_940175 = f',940175,e=>{{"use strict";e.s(["FILE_KIND_LABEL",0,{fk_json}])}}'

    c00 = c00[:m1] + new_519441 + new_793877 + new_940175 + c00[m4:]
    c00 = replace_i18n_objects(c00, vi_to_16)
    open(p_00, "w", encoding="utf-8").write(c00)

    # ------------------------------------------------------------------
    # 7. 0_lvf6fjktcy0.js (Dashboard: 16 ngôn ngữ + mount-guarded CategoryQuickGrid để 0 lỗi #418)
    # ------------------------------------------------------------------
    p_0l = os.path.join(CHUNKS_DIR, "0_lvf6fjktcy0.js")
    c0l = open(p_0l, encoding="utf-8").read()

    # Dọn dead functions ep/ex (Sponsor slots) nếu còn
    if "function ex(){" in c0l and "function ep(){" in c0l:
        ie1 = c0l.index("function ex(){")
        ie2 = c0l.index("let ef=[10]")
        c0l = c0l[:ie1] + c0l[ie2:]

    # Fix DropZone X action labels: dùng toolText(e) thay cho o({en:(e.action??e.name)})
    c0l = c0l.replace("o({en:(e.action??e.name)})", "(d(e).action??d(e).name)")
    c0l = c0l.replace("o({en:(e.action?e.name:e.description)})", "(d(e).action?d(e).name:d(e).description)")

    # Gỡ nút "Mã nguồn GitHub" (Coffee) thừa ở Hero CTA để khớp 100% DOM SSR của index.html (đã có nút ở Footer)
    if '"data-support-link":!0' in c0l:
        dsl_start = c0l.index('(0,a.jsxs)("a",{"data-support-link":!0')
        dsl_end = c0l.index('(0,a.jsxs)(s.default,{href:"/contact/"', dsl_start)
        c0l = c0l[:dsl_start] + c0l[dsl_end:]

    # Thêm state K (`mounted`) ở đầu Dashboard để tránh mismatch khi hydrate cột phải Hero
    dash_sig = '"Dashboard",0,function(){let e=(0,T.useFavorites)(),'
    if "let[K,sK]=(0,r.useState)(!1);" not in c0l:
        c0l = must_replace(
            c0l,
            dash_sig,
            dash_sig.replace('let e=', 'let[K,sK]=(0,r.useState)(!1);(0,r.useEffect)(()=>sK(!0),[]);let e='),
            "Dashboard mounted state",
        )

    # Thay khối cột phải Hero bằng phiên bản 16 ngôn ngữ + guard `K&&...`
    m_col = re.search(r',\((?:0,a\.jsxs|0,a\.jsx)\)\("div",\{className:"anim-rise flex flex-col gap-3 self-start \[animation-delay:60ms\]"', c0l)
    assert m_col, "Cannot find Hero right column in 0_lvf6fjktcy0.js"
    sp_col_start = m_col.start()
    sp_col_end = c0l.index(',(0,a.jsx)(_.MobileCategoryStrip,{})')
    explore_obj = js_obj_from_dict(static_ui["Explore 12 categories"])
    tools_word_obj = js_obj_from_dict(static_ui["tools"])
    new_hero_right = (
        ',(0,a.jsx)("div",{className:"anim-rise flex flex-col gap-3 self-start [animation-delay:60ms]",children:K&&(0,a.jsxs)(a.Fragment,{children:['
        f'(0,a.jsx)("p",{{className:"label",children:d({explore_obj})}}),'
        '(0,a.jsx)("div",{className:"grid grid-cols-2 gap-2.5 sm:grid-cols-3 lg:grid-cols-2",children:w.CATEGORIES.map(e=>(0,a.jsxs)(s.default,{'
        'href:c((0,w.categoryHref)(e.id)),style:{"--cat":e.color},'
        'className:"press flex min-w-0 items-center gap-2.5 rounded-md border-2 border-[var(--ink)] bg-[var(--surface)] p-2.5 shadow-[var(--sh-sm)]",'
        'children:['
        '(0,a.jsx)("span",{className:"flex size-9 shrink-0 items-center justify-center rounded-[4px] border-2 border-[var(--ink)] bg-[var(--cat)] text-[#111]","aria-hidden":!0,children:(0,a.jsx)(e.icon,{className:"size-4",strokeWidth:2.5})}),'
        '(0,a.jsxs)("span",{className:"flex min-w-0 flex-1 flex-col leading-tight",children:['
        '(0,a.jsx)("span",{className:"truncate text-[14.5px] font-black",children:m(e).name}),'
        f'(0,a.jsxs)("span",{{className:"font-mono text-[11px] font-bold text-[var(--ink-2)]",children:[(0,z.categoryCount)(e.id)," ",d({tools_word_obj})]}})'
        ']}),'
        '(0,a.jsx)(t.ArrowRight,{className:"ms-auto size-4 shrink-0",strokeWidth:2.5,"aria-hidden":!0})'
        ']},e.id))})'
        ']})})'
    )
    c0l = c0l[:sp_col_start] + new_hero_right + ']})' + c0l[sp_col_end:]

    # Cập nhật Footer 16 ngôn ngữ + ghi nguồn Jellykit
    f_start = c0l.index(',(0,a.jsxs)("footer",{className:"flex flex-wrap items-center gap-4 border-t-2 border-[var(--ink)] pt-6"')
    f_end = c0l.index(',(0,a.jsx)("nav",{"aria-label":"Footer"')
    nothing_obj = js_obj_from_dict(static_ui["Nothing leaves your device."])
    gh_btn_obj = js_obj_from_dict(static_ui["GitHub Source"])
    cust_by_obj = js_obj_from_dict(static_ui["Vietnamese edition by"])
    based_on_obj = js_obj_from_dict(static_ui["Inspired by"])
    contact_obj = js_obj_from_dict(static_ui["Contact"])
    new_footer = (
        ',(0,a.jsxs)("footer",{className:"flex flex-wrap items-center gap-4 border-t-2 border-[var(--ink)] pt-6",children:['
        '(0,a.jsx)("p",{className:"text-[28px] leading-none font-black tracking-[-0.04em] uppercase",children:"KHOCONGCU."}),'
        f'(0,a.jsx)("p",{{className:"text-[14px] font-medium",children:d({nothing_obj})}}),'
        f'(0,a.jsx)("a",{{href:"{github_repo}",target:"_blank",rel:"noopener noreferrer",className:"press inline-flex h-9 items-center gap-2 rounded-md border-2 border-[var(--ink)] bg-[var(--yellow)] px-3 text-[13px] font-black text-[#111] shadow-[var(--sh-sm)]",children:d({gh_btn_obj})}}),'
        '(0,a.jsxs)("p",{className:"w-full text-[14px] font-medium md:order-last",children:['
        f'd({cust_by_obj}),'
        f'(0,a.jsx)("a",{{href:"{github_repo}",target:"_blank",rel:"noopener noreferrer",className:"font-bold underline decoration-2 underline-offset-2",children:"thanhlampro1012"}}),'
        f'd({based_on_obj}),'
        '(0,a.jsx)("a",{href:"https://jellykit.site/",target:"_blank",rel:"noopener noreferrer",className:"font-bold underline decoration-2 underline-offset-2",children:"Jellykit"}),'
        '" · ",'
        f'(0,a.jsx)(s.default,{{href:"/contact/",className:"font-bold underline decoration-2 underline-offset-2",children:d({contact_obj})}})'
        ']})'
    )
    c0l = c0l[:f_start] + new_footer + c0l[f_end:]

    c0l = replace_i18n_objects(c0l, vi_to_16)
    c0l = c0l.replace('vi:`Cũng trong nhóm ${(0,w.getCategory)(e).name}`,en:`Also in ${(0,w.getCategory)(e).name}`', 'vi:`Cũng trong nhóm ${d}`,en:`Also in ${d}`')
    open(p_0l, "w", encoding="utf-8").write(c0l)

    # ------------------------------------------------------------------
    # 8. 2t1xmv-t1_k2-.js (CategoryView 16 ngôn ngữ)
    # ------------------------------------------------------------------
    p_2t = os.path.join(CHUNKS_DIR, "2t1xmv-t1_k2-.js")
    c2t = open(p_2t, encoding="utf-8").read()
    c2t = replace_i18n_objects(c2t, vi_to_16)
    open(p_2t, "w", encoding="utf-8").write(c2t)

    # ------------------------------------------------------------------
    # 9. 3zmf3qoys3kun.js (ToolShell + dynamic document.title)
    # ------------------------------------------------------------------
    p_3z = os.path.join(CHUNKS_DIR, "3zmf3qoys3kun.js")
    c3z = open(p_3z, encoding="utf-8").read()
    c3z = replace_i18n_objects(c3z, vi_to_16)
    old_th = 'let o,m=(0,l.getTool)(e),[h]=(0,t.useState)(()=>(0,r.peekHandoff)(e)),[d,u]=(0,t.useState)(!1);if((0,t.useEffect)(()=>u(!0),[]),(0,t.useEffect)(()=>{(0,r.clearHandoff)(e),m&&(document.title=`${m.name} | khocongcu`,'
    if '__tt=(0,T.useToolText)()' not in c3z:
        c3z = must_replace(
            c3z,
            old_th,
            'let o,m=(0,l.getTool)(e),__tt=(0,T.useToolText)(),[h]=(0,t.useState)(()=>(0,r.peekHandoff)(e)),[d,u]=(0,t.useState)(!1);if((0,t.useEffect)(()=>u(!0),[]),(0,t.useEffect)(()=>{(0,r.clearHandoff)(e),m&&(document.title=`${__tt(m).name} | khocongcu`,',
            "ToolHost dynamic title",
        )
        c3z = must_replace(
            c3z,
            '(0,c.recordRecentFiles)(h.files,e).catch(()=>{}))},[e,m]),!m)',
            '(0,c.recordRecentFiles)(h.files,e).catch(()=>{}))},[e,m,__tt]),!m)',
            "ToolHost useEffect deps",
        )
    open(p_3z, "w", encoding="utf-8").write(c3z)

    # ------------------------------------------------------------------
    # 10. 1yg_thpjc3v05.js (CommandPalette dùng useToolText & useCategoryText)
    # ------------------------------------------------------------------
    p_1y = os.path.join(CHUNKS_DIR, "1yg_thpjc3v05.js")
    c1y = open(p_1y, encoding="utf-8").read()
    if "e.i(502386)" not in c1y:
        c1y = must_replace(
            c1y,
            "E=e.i(590188),N=e.i(271145);function I(){",
            "E=e.i(590188),N=e.i(271145),Q=e.i(502386);function I(){",
            "CommandPalette import 502386",
        )
        c1y = must_replace(
            c1y,
            "L=(0,C.useRecentFiles)();",
            "L=(0,C.useRecentFiles)(),tt=(0,Q.useToolText)(),ct=(0,Q.useCategoryText)();",
            "CommandPalette hooks",
        )
        c1y = must_replace(
            c1y,
            "let e=e=>t=>{let r;return{id:`${e}:${t.id}`,tool:t,label:t.name,hint:t.description,",
            "let e=e=>t=>{let r,tx=tt(t);return{id:`${e}:${t.id}`,tool:t,label:tx.name,hint:tx.description,",
            "CommandPalette toolText",
        )
        c1y = must_replace(
            c1y,
            "a=y.CATEGORIES.map(e=>({id:`cat:${e.id}`,label:e.title,hint:e.description,",
            "a=y.CATEGORIES.map(e=>{let cx=ct(e);return{id:`cat:${e.id}`,label:cx.title,hint:cx.description,",
            "CommandPalette categoryText start",
        )
        c1y = must_replace(
            c1y,
            "run:t((0,y.categoryHref)(e.id))})),s=L.map(",
            "run:t((0,y.categoryHref)(e.id))}}),s=L.map(",
            "CommandPalette categoryText end",
        )
        c1y = must_replace(
            c1y,
            "[i,D,F,L,n])",
            "[i,D,F,L,n,tt,ct])",
            "CommandPalette deps",
        )
        open(p_1y, "w", encoding="utf-8").write(c1y)
    print("Core JS chunks upgraded to 16 languages!", flush=True)


def build_ssr_replacements(cfg: dict, vi_tools: dict, vi_ui: dict, vi_cats_data: dict, upstream_i18n: dict, vi_static: dict):
    """Tạo bộ từ điển tra cứu O(1) và cặp thay thế nhanh cho SSR HTML & RSC Flight."""
    exact_pairs = list(vi_static["exact_replacements"])

    en_cats = upstream_i18n["en_categories"]
    vi_cats = vi_cats_data["categories"]
    for cid in sorted(en_cats.keys(), key=lambda c: len(en_cats[c]["title"]), reverse=True):
        ec, vc = en_cats[cid], vi_cats[cid]
        exact_pairs.append((ec["description"], vc["description"]))
        if ec["title"] != vc["title"] and ec["title"] != ec["name"]:
            exact_pairs.append((ec["title"], vc["title"]))
            esc_t = html_lib.escape(ec["title"])
            if esc_t != ec["title"]:
                exact_pairs.append((esc_t, html_lib.escape(vc["title"])))

    # Từ điển O(1) thay thế các text node `>text<` và JSON props `"children":"text"`, `"placeholder":"text"`, `"aria-label":"text"`
    text_dict = {}
    for cid, ec in en_cats.items():
        vc = vi_cats[cid]
        if ec["name"] != vc["name"]:
            text_dict[ec["name"]] = vc["name"]
    for tid, et in upstream_i18n["en_tools"].items():
        vt = vi_tools.get(tid)
        if not vt:
            continue
        if et["description"] != vt["description"]:
            text_dict[et["description"]] = vt["description"]
            esc_d = html_lib.escape(et["description"])
            if esc_d != et["description"]:
                text_dict[esc_d] = vt["description"]
                text_dict[esc_d.replace("&#x27;", "&#x27;")] = vt["description"]
        if et["name"] != vt["name"]:
            text_dict[et["name"]] = vt["name"]
            esc_n = html_lib.escape(et["name"])
            if esc_n != et["name"]:
                text_dict[esc_n] = vt["name"]
    # Thêm FILE_KIND_LABEL (Image -> Hình ảnh, Audio -> Âm thanh, ZIP archive -> Tệp nén ZIP...)
    en_fk = {
        "Image": "Hình ảnh", "ZIP archive": "Tệp nén ZIP", "Text": "Văn bản",
        "Font": "Phông chữ", "Audio": "Âm thanh", "File": "Tệp",
    }
    for k, v in en_fk.items():
        text_dict[k] = v
    for en_s, vi_s in vi_ui.items():
        if en_s != vi_s:
            text_dict[en_s] = vi_s

    # Gộp exact_pairs thành 1 regex hợp nhất (single pass!)
    dedup_pairs = []
    seen = set()
    for a, b in exact_pairs:
        if a and a != b and a not in seen:
            seen.add(a)
            dedup_pairs.append((a, b))
    dedup_pairs.sort(key=lambda kv: len(kv[0]), reverse=True)
    pair_map = dict(dedup_pairs)
    pair_rx = re.compile("|".join(re.escape(k) for k, _ in dedup_pairs))
    return pair_rx, pair_map, text_dict


def apply_ssr_transforms(seg: str, pair_rx, pair_map: dict, text_dict: dict, vi_static: dict, tool_id: str | None, vi_tools: dict, en_tools: dict) -> str:
    # 1. Đường dẫn subpath & xóa các thẻ script/preload thừa
    seg = seg.replace(':HC["/",""]', ':HC["/kho-cong-cu",""]')
    seg = seg.replace('["$","html",null,{"lang":"en"', '["$","html",null,{"lang":"vi"')
    if "analytics.jellykit.site" in seg:
        seg = re.sub(r'\["\$","\$L[0-9a-f]+",null,\{"src":"https://analytics\.jellykit\.site/script\.js"[^]]*\}\]', 'null', seg)

    # 2. Thay đoạn giới thiệu riêng của từng công cụ ngay dưới H2 bằng mô tả tiếng Việt chuẩn
    if tool_id and tool_id in vi_tools:
        vt = vi_tools[tool_id]
        et = en_tools.get(tool_id, {})
        en_name = et.get("name", "")
        if en_name:
            seg = re.sub(r'(?<![a-z0-9/-])' + re.escape(en_name) + r'(?![a-z0-9/-])', lambda _: vt["name"], seg)
        seg = re.sub(
            r'(<p class="mt-3 max-w-\[60ch\] text-\[16px\] leading-relaxed">).*?(</p>)',
            lambda m: m.group(1) + vt["description"] + m.group(2),
            seg,
            count=1,
        )
        seg = re.sub(
            r'(\{"className":"mt-3 max-w-\[60ch\] text-\[16px\] leading-relaxed","children":)"(?:\\.|[^"\\])*"(\})',
            lambda m: m.group(1) + json.dumps(vt["description"], ensure_ascii=False) + m.group(2),
            seg,
            count=1,
        )

    # 3. Các mẫu câu động (Step 1, FAQ, All X ->, X tools, Filter X tools)
    drop_map = vi_static["drop_target_map"]
    def repl_drop(m):
        tool, kind = m.group(1), m.group(2)
        return f"Mở {tool} và kéo thả {drop_map.get(kind, kind)} vào trang, hoặc nhấp để chọn tệp từ máy."

    if "Open " in seg:
        seg = re.sub(r"Open ([^\"<>]{2,90}?) and drop your ([A-Za-z ]{2,30}?) onto the page, or click to choose (?:it|them)\.", repl_drop, seg)
        seg = re.sub(r"Open ([^\"<>]{2,90}?) and enter your values or choose your settings\.", r"Mở \1 và nhập thông số hoặc chọn thiết lập bạn muốn.", seg)
        seg = re.sub(r"Open ([^\"<>]{2,90}?) and paste or type your input\.", r"Mở \1 và dán hoặc nhập nội dung cần xử lý.", seg)
        seg = re.sub(
            r"Open ([^\"<>]{2,90}?) on (?:Jellykit|khocongcu) \(([^)]{5,120})\)\. (?:Drop your [^.\"]{5,90} onto the page, or click to choose (?:it|them)|Enter your values or choose your settings|Paste or type your input)\. It’s completely free, with no sign-up, no watermark and no upload\.",
            r"Truy cập \1 trên khocongcu (\2), chọn tệp hoặc nhập dữ liệu trực tiếp trên trang. Công cụ hoàn toàn miễn phí, không cần đăng ký, không đóng dấu watermark và không tải tệp lên máy chủ.",
            seg,
        )
    if "How to " in seg or "How do I " in seg or "Which files does " in seg:
        seg = re.sub(r"How to ([^\"<>]{2,90}?) for free, with no upload", r"Hướng dẫn thực hiện trực tuyến miễn phí, không cần tải lên", seg)
        seg = re.sub(r"How to use ([^\"<>]{2,90})", r"Cách sử dụng \1", seg)
        seg = re.sub(r"How do I (?:use )?([^?\"<>]{2,90}?) for free\?", r"Làm thế nào để sử dụng công cụ này miễn phí?", seg)
        seg = re.sub(r"Which files does ([^?\"<>]{2,90}?) accept\?", r"\1 hỗ trợ những loại tệp nào?", seg)
    if "runs entirely in your browser" in seg:
        seg = re.sub(
            r"No\. ([^\"<>]{2,90}?) runs entirely in your browser on your own device, so your [a-zA-Z ]{2,30} (?:are|is) never uploaded\. After your first visit it even works offline\.",
            r"Không. \1 chạy hoàn toàn ngay trong trình duyệt trên thiết bị của bạn, nên dữ liệu không bao giờ bị tải lên máy chủ.",
            seg,
        )
    if "Files are opened directly from your device." in seg:
        seg = re.sub(r"([A-Za-z, ]{2,50}), and you can add several files at once\. Files are opened directly from your device\.", r"Hỗ trợ \1 (có thể chọn nhiều tệp cùng lúc). Tệp được mở trực tiếp từ thiết bị của bạn.", seg)
        seg = re.sub(r"([A-Za-z, ]{2,50})\. Files are opened directly from your device\.", r"Định dạng \1. Tệp được mở trực tiếp ngay trên thiết bị của bạn.", seg)

    seg = re.sub(r'>All (\d+) →<', r'>Tất cả \1 →<', seg)
    seg = re.sub(r'>All (\d+)<', r'>Tất cả \1<', seg)
    seg = re.sub(r'>Browse (\d+) tools<', r'>Khám phá \1 công cụ<', seg)
    seg = re.sub(r'>Also in ([^<]+)<', lambda m: f'>Cũng trong nhóm {text_dict.get(m.group(1), m.group(1))}<', seg)
    seg = re.sub(r'aria-label="All (\d+) ([^"]+)"', lambda m: f'aria-label="Tất cả {m.group(1)} công cụ {text_dict.get(m.group(2), m.group(2))}"', seg)
    seg = re.sub(r'aria-label="Tất cả (\d+) công cụ (Images|PDF|Data|Developer|Text|Design|Files|Utilities|Business|Social|Security|Media) tools"', lambda m: f'aria-label="Tất cả {m.group(1)} công cụ {text_dict.get(m.group(2) + " tools", m.group(2))}"', seg)
    seg = re.sub(r'"children":\["All ",(\d+)," →"\]', r'"children":["Tất cả ",\1," →"]', seg)
    seg = re.sub(r'>(\d+) tools<', r'>\1 công cụ<', seg)
    seg = re.sub(r'"children":\[(\d+)," tools"\]', r'"children":[\1," công cụ"]', seg)
    seg = re.sub(r'placeholder="Filter (\d+) tools"', r'placeholder="Lọc trong \1 công cụ"', seg)
    seg = re.sub(r'"placeholder":"Filter (\d+) tools"', r'"placeholder":"Lọc trong \1 công cụ"', seg)
    seg = re.sub(r'aria-label="(Collapse|Expand) ([^"]+)"', lambda m: f'aria-label="{"Thu gọn" if m.group(1)=="Collapse" else "Mở rộng"} {m.group(2)}"', seg)
    if "All " in seg:
        seg = re.sub(r'>All (\d+) ([^<]{1,60}) tools<', lambda m: f'>Tất cả {m.group(1)} công cụ {text_dict.get(m.group(2), m.group(2))}<', seg)
        seg = re.sub(r'>All <!-- -->([^<]{1,60})<!-- --> tools →</a>', lambda m: f'>Tất cả công cụ <!-- -->{text_dict.get(m.group(1), m.group(1))}<!-- --> →</a>', seg)
        seg = re.sub(r'"children":\["All ","([^"]{1,60})"," tools →"\]', lambda m: f'"children":["Tất cả công cụ ",{json.dumps(text_dict.get(m.group(1), m.group(1)), ensure_ascii=False)}," →"]', seg)
        seg = re.sub(r'>All ([^<]{1,60}) tools<', lambda m: f'>Tất cả công cụ {text_dict.get(m.group(1), m.group(1))}<', seg)
    if "Tất cả công cụ " in seg:
        seg = re.sub(r'>Tất cả công cụ (\d+) ([^<]{1,60})<', lambda m: f'>Tất cả {m.group(1)} công cụ {text_dict.get(m.group(2), m.group(2))}<', seg)
    seg = re.sub(r'>Tất cả công cụ (Images|PDF|Data|Developer|Text|Design|Files|Utilities|Business|Social|Security|Media)<', lambda m: f'>Tất cả công cụ {text_dict.get(m.group(1), m.group(1))}<', seg)
    seg = seg.replace("Tự động nhận diện định dạng &amp; gợi ý công cụ phù hợp.", "Tự động nhận diện định dạng &amp; gợi ý công cụ.")
    seg = seg.replace("Tự động nhận diện định dạng & gợi ý công cụ phù hợp.", "Tự động nhận diện định dạng & gợi ý công cụ.")
    seg = seg.replace('>locally.<', '>ngay trên máy.<')
    seg = seg.replace('"children":"locally."', '"children":"ngay trên máy."')
    seg = re.sub(r'>Everything<br/>you need\.<br/>', r'>Mọi công cụ<br/>bạn cần.<br/>', seg)
    seg = seg.replace('>Right in your <', '>Ngay trên <')
    seg = seg.replace('>browser.<', '>trình duyệt.<')
    seg = seg.replace('<!-- --> <!-- -->All ', '<!-- --> <!-- -->Tất cả ')
    seg = seg.replace('<!-- --> tools<', '<!-- --> công cụ<')
    seg = seg.replace('<!-- --> categories<', '<!-- --> danh mục<')
    seg = seg.replace('<!-- --> uploads<', '<!-- --> tải lên máy chủ<')

    if '<footer class="flex flex-wrap items-center gap-4 border-t-2 border-[var(--ink)] pt-6">' in seg:
        seg = re.sub(
            r'<footer class="flex flex-wrap items-center gap-4 border-t-2 border-\[var\(--ink\)\] pt-6">.*?(<nav aria-label="Footer")',
            lambda m: (
                '<footer class="flex flex-wrap items-center gap-4 border-t-2 border-[var(--ink)] pt-6">'
                '<p class="text-[28px] leading-none font-black tracking-[-0.04em] uppercase">KHOCONGCU.</p>'
                '<p class="text-[14px] font-medium">Không dữ liệu nào rời khỏi thiết bị của bạn.</p>'
                '<a href="https://github.com/thanhlampro1012/kho-cong-cu" target="_blank" rel="noopener noreferrer" class="press inline-flex h-9 items-center gap-2 rounded-md border-2 border-[var(--ink)] bg-[var(--yellow)] px-3 text-[13px] font-black text-[#111] shadow-[var(--sh-sm)]">Mã nguồn GitHub</a>'
                '<p class="w-full text-[14px] font-medium md:order-last">Phiên bản tiếng Việt của <a href="https://github.com/thanhlampro1012/kho-cong-cu" target="_blank" rel="noopener noreferrer" class="font-bold underline decoration-2 underline-offset-2">thanhlampro1012</a> · Nguồn gốc giao diện &amp; bộ công cụ từ <a href="https://jellykit.site/" target="_blank" rel="noopener noreferrer" class="font-bold underline decoration-2 underline-offset-2">Jellykit</a> · <a class="font-bold underline decoration-2 underline-offset-2" href="/kho-cong-cu/contact/">Liên hệ</a></p>'
                + m.group(1)
            ),
            seg,
            count=1,
        )

    # 4. Single-pass exact replacements
    seg = pair_rx.sub(lambda m: pair_map[m.group(0)], seg)

    # Đồng bộ khối cuối trang Settings (Support Jellykit -> Mã nguồn & Ghi nguồn) để khớp 294ong4l3s_ob.js
    if "Support Jellykit" in seg:
        seg = re.sub(
            r'<div class="grid items-start gap-4 border-t-2 border-\[var\(--ink\)\] py-6[^"]*"><div><h2[^>]*>Support Jellykit</h2>.*?</a></div></div>',
            (
                '<div class="grid items-start gap-4 border-t-2 border-[var(--ink)] py-6 first-of-type:border-t-0 first-of-type:pt-0 md:grid-cols-[minmax(0,1fr)_minmax(0,1fr)] md:gap-10">'
                '<div><h2 class="text-[18px] leading-tight font-black tracking-[-0.02em] uppercase">Mã nguồn &amp; Ghi nguồn</h2>'
                '<div class="mt-1.5 text-[14px] leading-relaxed text-secondary">khocongcu miễn phí 100%, không quảng cáo, không cần tài khoản. Phát triển bản tiếng Việt dựa trên nguồn gốc từ Jellykit.</div></div>'
                '<div class="flex flex-wrap items-center gap-3 md:justify-end"><a href="https://github.com/thanhlampro1012/kho-cong-cu" target="_blank" rel="noopener noreferrer" '
                'class="press inline-flex h-10 items-center gap-2 rounded-md border-2 border-[var(--ink)] bg-[var(--yellow)] px-4 text-sm font-black text-[#111] shadow-[var(--sh-sm)]">Xem trên GitHub</a></div></div>'
            ),
            seg,
            count=1,
        )

    # Đồng bộ 3 section cuối trang Privacy (Umami/Support/Questions -> Không theo dõi người dùng + Mã nguồn & Nguồn gốc)
    if "Umami analytics" in seg or "Buy Me a Coffee" in seg:
        seg = re.sub(
            r'<section class="grid gap-3 border-t-2 border-\[var\(--ink\)\] py-8 md:grid-cols-\[220px_minmax\(0,1fr\)\] md:gap-10"><h2[^>]*>(?:Analytics|Thống kê truy cập)</h2>.*?</article>',
            (
                '<section class="grid gap-3 border-t-2 border-[var(--ink)] py-8 md:grid-cols-[220px_minmax(0,1fr)] md:gap-10">'
                '<h2 class="text-[20px] leading-tight font-black tracking-[-0.02em] uppercase">Không theo dõi người dùng</h2>'
                '<div class="flex flex-col gap-3 text-[15px] leading-relaxed"><p>khocongcu không sử dụng cookie quảng cáo hay trình theo dõi bên thứ ba. Nội dung tệp tin và văn bản bạn nhập vào công cụ hoàn toàn ở lại trong trình duyệt này.</p></div></section>'
                '<section class="grid gap-3 border-t-2 border-[var(--ink)] py-8 md:grid-cols-[220px_minmax(0,1fr)] md:gap-10">'
                '<h2 class="text-[20px] leading-tight font-black tracking-[-0.02em] uppercase">Mã nguồn &amp; Nguồn gốc</h2>'
                '<div class="flex flex-col gap-3 text-[15px] leading-relaxed"><p>Phiên bản tiếng Việt khocongcu được quản lý tại '
                '<a href="https://github.com/thanhlampro1012/kho-cong-cu" target="_blank" rel="noopener noreferrer" class="font-bold underline decoration-2 underline-offset-2">GitHub (thanhlampro1012/kho-cong-cu)</a>'
                ', xây dựng dựa trên thiết kế và bộ công cụ gốc từ '
                '<a href="https://jellykit.site/" target="_blank" rel="noopener noreferrer" class="font-bold underline decoration-2 underline-offset-2">Jellykit</a>.</p></div></section></article>'
            ),
            seg,
            count=1,
        )

    # Bỏ khoảng trắng dư trước </h1> của Privacy khi cần & đồng bộ "Công cụ của bạn"
    seg = seg.replace('>Your tools<', '>Công cụ của bạn<')
    seg = seg.replace('? Tell me on<!-- -->', '? Gửi phản hồi tại<!-- -->')
    seg = seg.replace('</a> or<!-- -->', '</a> hoặc báo lỗi qua<!-- -->')
    seg = seg.replace('X (<!-- -->kho-cong-cu<!-- -->)', 'GitHub (<!-- -->kho-cong-cu<!-- -->)')
    seg = seg.replace('"X (","kho-cong-cu",")"', '"GitHub (","kho-cong-cu",")"')
    seg = seg.replace('>by email</a>', '>GitHub Issues</a>')
    seg = seg.replace('"children":"by email"', '"children":"GitHub Issues"')
    seg = seg.replace('" hoặc xem"', '" hoặc báo lỗi qua"')
    seg = seg.replace('</a> or<!-- -->', '</a> hoặc báo lỗi qua<!-- -->')
    seg = seg.replace('</a> hoặc xem<!-- -->', '</a> hoặc báo lỗi qua<!-- -->')
    seg = seg.replace('X (<!-- -->kho-cong-cu<!-- -->)', 'GitHub (<!-- -->kho-cong-cu<!-- -->)')
    seg = seg.replace('"X (","kho-cong-cu",")"', '"GitHub (","kho-cong-cu",")"')
    seg = seg.replace('>by email</a>', '>GitHub Issues</a>')
    seg = seg.replace('"children":"by email"', '"children":"GitHub Issues"')
    seg = re.sub(
        r'>(Image|ZIP archive|Text|Font|Audio|File)( · [^<]+)<',
        lambda m: f'>{text_dict.get(m.group(1), m.group(1))}{m.group(2)}<',
        seg,
    )
    # Chuẩn hóa mô tả của loan-calculator & mortgage-calculator theo đúng tool card
    if "loan-calculator" in seg:
        seg = re.sub(
            r'(loan-calculator.{0,600}?<h3[^>]*>Tính khoản vay</h3><p class="mt-1 line-clamp-2 text-\[13px\] leading-snug text-secondary">)[^<]+(</p>)',
            r'\1Tính tiền trả hằng tháng, tổng tiền lãi và lịch trả nợ chi tiết\2',
            seg,
        )
    if "mortgage-calculator" in seg:
        seg = re.sub(
            r'(mortgage-calculator.{0,600}?<h3[^>]*>Tính vay mua nhà</h3><p class="mt-1 line-clamp-2 text-\[13px\] leading-snug text-secondary">)[^<]+(</p>)',
            r'\1Tính khoản trả góp hằng tháng, tổng lãi vay thế chấp và bảng khấu hao nợ\2',
            seg,
        )

    if 'html-decode' in seg or 'Chuyển các thực thể như' in seg:
        seg = seg.replace('Chuyển các thực thể như &amp;amp; và &amp;#x27; về lại ký tự gốc', 'Giải mã các thực thể HTML (entities) trong văn bản về lại ký tự gốc')
        seg = seg.replace('Chuyển các thực thể như &amp; và &#x27; về lại ký tự gốc', 'Giải mã các thực thể HTML (entities) trong văn bản về lại ký tự gốc')
        seg = seg.replace("Chuyển các thực thể như & và ' về lại ký tự gốc", 'Giải mã các thực thể HTML (entities) trong văn bản về lại ký tự gốc')

    # Đồng bộ đoạn cuối HTML SSR của trang Contact với RSC payload (b:) của contact/index.html & .txt
    if "khocongcu hoàn toàn miễn phí (phát triển dựa trên Jellykit). Bạn có thể" in seg:
        seg = re.sub(
            r'<p class="mt-10 text-\[15px\]">khocongcu hoàn toàn miễn phí \(phát triển dựa trên Jellykit\)\. Bạn có thể.*?</p>',
            (
                '<p class="mt-10 text-[15px]">khocongcu hoàn toàn miễn phí. Bạn có thể xem<!-- --> '
                '<a href="https://github.com/thanhlampro1012/kho-cong-cu" target="_blank" rel="noopener noreferrer" '
                'class="press inline-flex h-9 items-center gap-2 rounded-md border-2 border-[var(--ink)] bg-[var(--yellow)] px-3 text-[13px] font-black text-[#111] shadow-[var(--sh-sm)]">Mã nguồn GitHub</a>'
                '. Tìm hiểu cách tệp được xử lý tại<!-- --> '
                '<a class="font-bold underline decoration-2 underline-offset-2" href="/kho-cong-cu/privacy/">Trung tâm riêng tư</a>.</p>'
            ),
            seg,
            count=1,
        )

    # Chuẩn hóa lại các vị trí dùng category.name ("Tiện ích") bị lần build trước thay thành category.title ("Tiện ích hằng ngày")
    if "Tiện ích hằng ngày" in seg:
        seg = seg.replace('<span class="truncate">Tiện ích hằng ngày</span>', '<span class="truncate">Tiện ích</span>')
        seg = seg.replace('<span class="label">Tiện ích hằng ngày</span>', '<span class="label">Tiện ích</span>')
        seg = seg.replace('<span class="block truncate text-[12px] text-secondary">Tiện ích hằng ngày</span>', '<span class="block truncate text-[12px] text-secondary">Tiện ích</span>')
        seg = seg.replace('<span class="text-[14px] leading-tight font-black uppercase">Tiện ích hằng ngày</span>', '<span class="text-[14px] leading-tight font-black uppercase">Tiện ích</span>')
        seg = seg.replace('</span>Tiện ích hằng ngày</p>', '</span>Tiện ích</p>')
        seg = seg.replace('aria-label="Mở rộng Tiện ích hằng ngày"', 'aria-label="Mở rộng Tiện ích"')
        seg = seg.replace('aria-label="Thu gọn Tiện ích hằng ngày"', 'aria-label="Thu gọn Tiện ích"')
        seg = seg.replace(' · <!-- -->Tiện ích hằng ngày</p>', ' · <!-- -->Tiện ích</p>')
        seg = seg.replace('</svg>Tiện ích hằng ngày</a>', '</svg>Tiện ích</a>')
        seg = seg.replace('>Tiện ích hằng ngày</a>', '>Tiện ích</a>')
        seg = seg.replace('Tất cả công cụ Tiện ích hằng ngày', 'Tất cả công cụ Tiện ích')
        seg = seg.replace('Lọc công cụ Tiện ích hằng ngày', 'Lọc công cụ Tiện ích')
        seg = seg.replace('Cũng trong nhóm Tiện ích hằng ngày', 'Cũng trong nhóm Tiện ích')
        seg = re.sub(r'Tất cả (\d+) công cụ Tiện ích hằng ngày', r'Tất cả \1 công cụ Tiện ích', seg)

    # 5. Tra cứu từ điển O(1) cho HTML text nodes, attributes và RSC JSON props
    seg = re.sub(r'>([^<>]{2,360})<', lambda m: f'>{text_dict[m.group(1)]}<' if m.group(1) in text_dict else m.group(0), seg)
    seg = re.sub(r'>([^<>]{2,360})<', lambda m: (lambda u: f'>{text_dict[u]}<' if u in text_dict else m.group(0))(html_lib.unescape(m.group(1))), seg)
    seg = re.sub(r'\b(aria-label|placeholder)="([^"]{2,200})"', lambda m: f'{m.group(1)}="{text_dict[m.group(2)]}"' if m.group(2) in text_dict else m.group(0), seg)
    seg = re.sub(
        r'"(children|placeholder|aria-label)":"((?:[^"\\]|\\.){2,360})"',
        lambda m: (lambda val: f'"{m.group(1)}":{json.dumps(text_dict[val], ensure_ascii=False)}' if val in text_dict else m.group(0))(json.loads('"' + m.group(2) + '"')),
        seg,
    )
    return seg


def transform_rsc_bytes(raw_bytes: bytes, pair_rx, pair_map: dict, text_dict: dict, vi_static: dict, tool_id: str | None, vi_tools: dict, en_tools: dict) -> bytes:
    """Biến đổi payload RSC Flight đồng thời tính lại chính xác độ dài UTF-8 byte cho từng block `id:T<hex>,`."""
    out = bytearray()
    pos = 0
    pattern = re.compile(rb'(?:^|\n)([0-9a-f]+):T([0-9a-f]+),')
    while True:
        m = pattern.search(raw_bytes, pos)
        if not m:
            tail = raw_bytes[pos:].decode("utf-8")
            out.extend(apply_ssr_transforms(tail, pair_rx, pair_map, text_dict, vi_static, tool_id, vi_tools, en_tools).encode("utf-8"))
            break
        prefix_start = m.start() + (1 if raw_bytes[m.start():m.start()+1] == b"\n" else 0)
        before = raw_bytes[pos:prefix_start].decode("utf-8")
        out.extend(apply_ssr_transforms(before, pair_rx, pair_map, text_dict, vi_static, tool_id, vi_tools, en_tools).encode("utf-8"))

        chunk_id = m.group(1).decode("ascii")
        hlen = int(m.group(2), 16)
        payload_start = m.end()
        payload_end = payload_start + hlen
        payload_str = raw_bytes[payload_start:payload_end].decode("utf-8")
        new_payload_bytes = apply_ssr_transforms(payload_str, pair_rx, pair_map, text_dict, vi_static, tool_id, vi_tools, en_tools).encode("utf-8")
        out.extend(f"{chunk_id}:T{len(new_payload_bytes):x},".encode("ascii"))
        out.extend(new_payload_bytes)
        pos = payload_end
    return bytes(out)


def sync_all_pages(cfg: dict, vi_tools: dict, vi_ui: dict, vi_cats_data: dict, upstream_i18n: dict, vi_static: dict):
    base_path = cfg["basePath"]
    pair_rx, pair_map, text_dict = build_ssr_replacements(cfg, vi_tools, vi_ui, vi_cats_data, upstream_i18n, vi_static)
    en_tools = upstream_i18n["en_tools"]

    head_bootstrap = (
        f'<script>(function(){{var p=location.pathname,b=(p==="{base_path}"||p.indexOf("{base_path}/")===0)?"{base_path}":"";'
        'window.__BASE_PATH__=b;window.__KHOCONGCU_LANG__="vi";window.TURBOPACK_CHUNK_BASE_PATH=b+"/_next/";})()</script>'
    )

    html_cnt = 0
    txt_cnt = 0
    for root, dirs, files in os.walk(ROOT):
        rel = os.path.relpath(root, ROOT)
        if rel.startswith((".git", "_next", "vendor", "src", "scripts", "_temp")):
            continue

        parts = rel.replace("\\", "/").split("/")
        tool_id = parts[1] if (len(parts) == 2 and parts[0] == "tools" and parts[1] in vi_tools) else None

        if "index.txt" in files:
            p_txt = os.path.join(root, "index.txt")
            raw_b = open(p_txt, "rb").read()
            new_b = transform_rsc_bytes(raw_b, pair_rx, pair_map, text_dict, vi_static, tool_id, vi_tools, en_tools)
            if new_b != raw_b:
                open(p_txt, "wb").write(new_b)
            txt_cnt += 1

        for fn in files:
            if not fn.endswith(".html"):
                continue
            p_html = os.path.join(root, fn)
            html = open(p_html, encoding="utf-8").read()

            html = re.sub(r'<script>\(function\(\)\{var p=location\.pathname,b=.*?TURBOPACK_CHUNK_BASE_PATH.*?\}\)\(\)</script>', "", html)
            if '<meta charSet="utf-8"/>' in html:
                html = html.replace('<meta charSet="utf-8"/>', '<meta charSet="utf-8"/>' + head_bootstrap, 1)
            else:
                html = html.replace("<head>", "<head>" + head_bootstrap, 1)

            tokens = re.split(r'(<script\b[^>]*>.*?</script>)', html, flags=re.S)
            for idx, tok in enumerate(tokens):
                if tok.startswith("<script") and 'type="application/ld+json"' not in tok:
                    if "self.__next_f.push([1," in tok:
                        m_f = re.match(r'^<script>self\.__next_f\.push\(\[1,(".*")\]\)</script>$', tok, flags=re.S)
                        if m_f:
                            inner = json.loads(m_f.group(1))
                            new_inner = transform_rsc_bytes(inner.encode("utf-8"), pair_rx, pair_map, text_dict, vi_static, tool_id, vi_tools, en_tools).decode("utf-8")
                            tokens[idx] = f"<script>self.__next_f.push([1,{json.dumps(new_inner, ensure_ascii=False)}])</script>"
                else:
                    tok = apply_ssr_transforms(tok, pair_rx, pair_map, text_dict, vi_static, tool_id, vi_tools, en_tools)
                    tokens[idx] = tok

            new_html = "".join(tokens)
            if new_html != html:
                open(p_html, "w", encoding="utf-8").write(new_html)
            html_cnt += 1

    print(f"Synced {html_cnt} HTML files and {txt_cnt} RSC .txt files!", flush=True)


def main():
    cfg = load_json("config.json")
    vi_tools = load_json("i18n/vi_tools.json")
    vi_ui = load_json("i18n/vi_ui.json")
    vi_cats_data = load_json("i18n/vi_categories.json")
    upstream_i18n = load_json("i18n/upstream_catalog_i18n.json")
    ui_locales = load_json("i18n/ui_locales.json")
    vi_static = load_json("i18n/vi_static.json")

    patch_core_chunks(cfg, vi_tools, vi_ui, vi_cats_data, upstream_i18n, ui_locales)
    sync_all_pages(cfg, vi_tools, vi_ui, vi_cats_data, upstream_i18n, vi_static)
    print("BUILD DONE!")


if __name__ == "__main__":
    main()
