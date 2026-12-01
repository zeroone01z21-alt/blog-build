#!/usr/bin/env python3
"""
فحص ميزانيات الأداء — القسم 13.4
=================================

يقيس مخرجات البناء ويفشل قبل النشر عند التجاوز.

القياس حجم النقل لا الحجم الخام
--------------------------------
النصوص (HTML/CSS/JS) تُقاس مضغوطة بـbrotli، والصور والخطوط بحجمها الفعلي
لأنها مضغوطة أصلًا. المبرّر الكامل في ترويسة `controls/budgets.json`.

الدرس الذي فرض هذا: على الموقع الرئيسي قِيس CSS خامًا فأعطى 120 كيلوبايت
وقاد إلى توصية بتقسيمه. القياس المضغوط الحقيقي كان **17**، والتقسيم كان
سيضرّ. **قِس ما يعبر السلك.**

المسار الحرج = HTML الصفحة + كل CSS + خط واحد + غلاف المقال.
تجاوز الغلاف كامل الدقة يُسجَّل كتنبيه إذا اجتازت بقية الصفحة الميزانية.
خط واحد لا كل الخطوط: الصفحة العربية لا تحمّل NeueMontreal والعكس، لأن
`unicode-range` يمنع المتصفح من جلب ما لا يحتاجه.

الاستخدام:
    python3 tools/check_budgets.py public
"""
import json
import os
import sys
from html.parser import HTMLParser
from urllib.parse import unquote, urlsplit

from check_content import load_schema

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

try:
    import brotli
    def squeeze(data):
        return len(brotli.compress(data, quality=11))
    METHOD = "brotli"
except ImportError:                       # لا نفشل لغياب مكتبة اختيارية
    import gzip
    def squeeze(data):
        return len(gzip.compress(data, 9))
    METHOD = "gzip (تقدير أعلى قليلًا من brotli)"


def budgets():
    path = os.path.join(ROOT, "controls", "budgets.json")
    return {b["id"]: b for b in json.load(open(path, encoding="utf-8"))["budgets"]}


def transfer(path):
    """حجم ما يعبر السلك: النصوص مضغوطة، الباقي كما هو."""
    ext = path.rsplit(".", 1)[-1].lower()
    raw = open(path, "rb").read()
    if ext in {"html", "css", "js", "json", "xml", "svg", "txt"}:
        return squeeze(raw)
    return len(raw)


def find_pages(root):
    for base, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if not d.startswith(".")]
        for f in files:
            if f == "index.html":
                yield os.path.join(base, f)


class PageImages(HTMLParser):
    def __init__(self):
        super().__init__()
        self.cover = ""
        self.thumbnails = set()
        self.in_responsive_picture = False

    @staticmethod
    def local_path(url):
        path = unquote(urlsplit(url).path)
        if url.startswith("/blog/") and ".." not in path.split("/"):
            return path.removeprefix("/blog/")
        return ""

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        classes = (attrs.get("class") or "").split()
        if tag == "picture":
            self.in_responsive_picture = "responsive-picture" in classes
        if tag == "img":
            path = self.local_path(attrs.get("src") or "")
            if "post-cover" in classes:
                self.cover = path
            if self.in_responsive_picture and path:
                self.thumbnails.add(path)
        if tag == "source" and self.in_responsive_picture:
            for candidate in (attrs.get("srcset") or "").split(","):
                parts = candidate.split()
                if parts:
                    path = self.local_path(parts[0])
                    if path:
                        self.thumbnails.add(path)

    def handle_endtag(self, tag):
        if tag == "picture":
            self.in_responsive_picture = False


def main():
    # --json-out: المشكلات نفسها منظّمةً مع مسار الصفحة أو الصورة، كي ينسب
    # بنّاء المدونة تجاوزًا في صفحة مقال إلى مقاله. المخرج النصّي لا يتغيّر.
    args = sys.argv[1:]
    json_out = None
    if "--json-out" in args:
        at = args.index("--json-out")
        json_out = args[at + 1] if at + 1 < len(args) else None
        del args[at:at + 2]
    out = args[0] if args else "public"
    if not os.path.isdir(out):
        print(f"  لا يوجد مجلد بناء: {out}")
        return 1

    caps = budgets()
    problems, warnings = [], []
    located = []          # (المسار داخل public أو "", الرسالة)
    print(f"  القياس: {METHOD}\n")

    css_dir = os.path.join(out, "css")
    fonts_dir = os.path.join(out, "fonts")
    css_total = sum(transfer(os.path.join(css_dir, f))
                    for f in os.listdir(css_dir)) if os.path.isdir(css_dir) else 0
    css_total += sum(transfer(os.path.join(fonts_dir, f))
                     for f in os.listdir(fonts_dir)
                     if f.endswith(".css")) if os.path.isdir(fonts_dir) else 0

    def font_bytes(prefix):
        if not os.path.isdir(fonts_dir):
            return 0
        return sum(os.path.getsize(os.path.join(fonts_dir, f))
                   for f in os.listdir(fonts_dir)
                   if f.startswith(prefix) and f.endswith(".woff2"))

    fonts_ar, fonts_en = font_bytes("cairo"), font_bytes("nm-")

    # أصول الموقع تُطلب من نطاقه لا من public/ — بلا ضمّها هنا تمرّ
    # البوابة وهي عمياء، وهو أسوأ من غيابها.
    ext = json.load(open(os.path.join(ROOT, "controls", "budgets.json"),
                         encoding="utf-8")).get("external_assets", {})
    css_total += ext.get("css_bytes", 0)
    if ext:
        print(f'  (يشمل {ext.get("css_bytes",0)/1024:.1f} KB من CSS الموقع '
              f'و {ext.get("deferred_js_bytes",0)/1024:.1f} KB جافاسكربت مؤجّل)\n')

    # 1) CSS
    cap = caps["css_total"]["max_bytes"]
    mark = "✅" if css_total <= cap else "❌"
    print(f"  CSS كامل        {css_total/1024:6.1f} / {cap/1024:5.0f} KB  {mark}")
    if css_total > cap:
        problems.append(caps["css_total"]["error_ar"].replace("{actual}", f"{css_total/1024:.1f} KB"))
        located.append(("", problems[-1]))

    # 2) الخطوط لكل لغة
    cap = caps["fonts_total"]["max_bytes"]
    for label, val in (("خطوط عربية", fonts_ar), ("خطوط إنجليزية", fonts_en)):
        if not val:
            continue
        mark = "✅" if val <= cap else "❌"
        print(f"  {label:<14} {val/1024:6.1f} / {cap/1024:5.0f} KB  {mark}")
        if val > cap:
            problems.append(f"{label}: " + caps["fonts_total"]["error_ar"].replace("{actual}", f"{val/1024:.1f} KB"))
            located.append(("", problems[-1]))

    pages = {}
    thumbnails = set()
    for page in find_pages(out):
        images = PageImages()
        with open(page, encoding="utf-8") as html:
            images.feed(html.read())
        pages[page] = images.cover
        thumbnails.update(images.thumbnails)

    # 3) حد المصغّرات وحد الملفات كاملة الدقة
    bundle = load_schema()["bundle"]
    thumbnail_budget = caps["single_image"]
    original_cap = bundle["max_image_bytes"]
    image_formats = set(bundle["image_formats"])
    sizes = {}
    for base, dirs, files in os.walk(out):
        dirs[:] = [d for d in dirs if not d.startswith(".")]
        for f in files:
            if f.rsplit(".", 1)[-1].lower() not in image_formats:
                continue
            file = os.path.join(base, f)
            rel = os.path.relpath(file, out).replace(os.sep, "/")
            size = sizes[rel] = os.path.getsize(file)
            if rel in thumbnails:
                limit = thumbnail_budget["max_bytes"]
                error = thumbnail_budget["error_ar"]
            else:
                limit = original_cap
                error = bundle["max_image_error_ar"]
            if size > limit:
                problems.append(error.replace("{name}", f)
                                .replace("{actual}", f"{size/1024:.0f} كيلوبايت"))
                located.append((rel, problems[-1]))

    # 4) المسار الحرج لكل صفحة
    cap = caps["critical_path"]["max_bytes"]
    worst = (0, "")
    for page, cover_path in pages.items():
        rel = os.path.relpath(page, out)
        font = fonts_ar if rel.startswith("ar" + os.sep) else fonts_en
        before_cover = transfer(page) + css_total + font
        total = before_cover + sizes.get(cover_path, 0)
        worst = max(worst, (total, rel))
        if before_cover > cap:
            problems.append(f"{rel}: " + caps["critical_path"]["error_ar"]
                            .replace("{actual}", f"{total/1024:.1f} KB"))
            located.append((rel, problems[-1]))
        elif total > cap:
            warnings.append(f"{rel}: الغلاف كامل الدقة يرفع المسار الحرج إلى {total/1024:.1f} KB.")
    if worst[0]:
        print(f"  أثقل مسار حرج  {worst[0]/1024:6.1f} / {cap/1024:5.0f} KB  "
              f"{'✅' if worst[0] <= cap else '⚠️'}  ({worst[1]})")

    if json_out:
        with open(json_out, "w", encoding="utf-8") as fh:
            json.dump([{"page": path.replace(os.sep, "/"), "message": message}
                       for path, message in located], fh, ensure_ascii=False, indent=2)

    if warnings:
        print()
        for w in warnings:
            print(f"  ⚠️  {w}")

    if problems:
        print(f"\n  ❌ {len(problems)} تجاوز — النشر متوقّف\n")
        for p in problems:
            print(f"     • {p}")
        print("\n  ⛔ لا تُرفع الحدود لتمرير البناء. القسم 13.4: الأداء لا يتآكل")
        print("     تدريجيًّا — البناء هو ما يمنع التراجع.")
        return 1

    print("\n  ✅ كل الميزانيات ضمن الحدود")
    return 0


if __name__ == "__main__":
    sys.exit(main())
