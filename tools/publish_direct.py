#!/usr/bin/env python3
"""
المقالات المباشرة: https://zero2one.sa/ar/<slug>/
=================================================

قرار السيو (2026-12-19): ثلاثة مقالات عربية فقط تعيش على روابط مباشرة
بلا `/blog/`، وتُفهرَس هناك. بقية المدونة العربية القديمة تبقى `noindex`.

Hugo لا يستطيع إخراج صفحة خارج مسار baseURL (`/blog/`)، لذلك نأخذ الصفحة
التي بناها Hugo في `public/ar/<slug>/index.html` ونكتب منها نسخة فعلية في
`site/ar/<slug>/index.html` بعد تغيير ثلاثة أشياء فقط:

1. كل رابط مطلق للصفحة نفسها (canonical وhreflang وog:url وJSON-LD)
   يصير الرابط المباشر. روابط الصور وغيرها (بعد الشرطة اسم ملف) لا تُمسّ.
2. وسم `robots` المانع للفهرسة يصير `index, follow`.
3. لا شيء غير ذلك — الأصول تبقى تحت `/blog/` كما هي.

لماذا ملفات فعلية لا قاعدة إعادة كتابة في `.htaccess`؟ لأن `.htaccess`
الجذر عطّل الموقع مرتين (2026)، ولأن Hostinger يقدّم الملف الفعلي كأي صفحة.

النسخة القديمة `/blog/ar/<slug>/` تبقى كما هي (`noindex`).

الفحص داخلي ولا يُخفَّف: أي مخالفة = خروج 1 = لا نشر.

الاستخدام:
    python3 tools/publish_direct.py <public> <مستودع الموقع>
"""
from __future__ import annotations

import re
import shutil
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
import indexing_policy  # noqa: E402

HOST = "https://zero2one.sa"


class DirectError(Exception):
    pass


def transform(html: str, slug: str) -> str:
    old = f"{HOST}/blog/ar/{slug}/"
    new = f"{HOST}/ar/{slug}/"
    # رابط الصفحة نفسها فقط: بعده علامة اقتباس أو إغلاق وسم أو فراغ. صور
    # المقال (…/{slug}/image.webp) تفشل في هذا الشرط فتبقى كما هي.
    out, n = re.subn(re.escape(old) + r"""(?=["'<>\s]|$)""", new, html)
    if n < 3:
        raise DirectError(f"{slug}: وجدت {n} رابطًا للصفحة نفسها فقط (المتوقع ≥ 3)")

    robots = re.compile(r"""<meta\s+name=["']?robots["']?\s+content=["']?[^>]*>""", re.I)
    found = robots.findall(out)
    if len(found) != 1 or "noindex" not in found[0].lower():
        raise DirectError(f"{slug}: وسم robots غير متوقع: {found}")
    out = robots.sub('<meta name=robots content="index, follow">', out, count=1)
    return out


def verify(html: str, slug: str) -> None:
    new = f"{HOST}/ar/{slug}/"
    if "noindex" in html.lower():
        raise DirectError(f"{slug}: بقي noindex في النسخة المباشرة")
    canon = re.search(r"""<link\s+rel=["']?canonical["']?\s+href=["']?([^"'>\s]+)""", html)
    if not canon or canon.group(1) != new:
        raise DirectError(f"{slug}: canonical = {canon.group(1) if canon else None} (المتوقع {new})")
    left = re.findall(
        re.escape(f"{HOST}/blog/ar/{slug}/") + r"""(?=["'<>\s]|$)""", html)
    if left:
        raise DirectError(f"{slug}: بقي {len(left)} رابط مطلق قديم للصفحة")


def publish(public: Path, site: Path) -> list[str]:
    done = []
    for slug in indexing_policy.direct_articles():
        src = public / "ar" / slug / "index.html"
        if not src.is_file():
            # مقال معطوب يُحجز في build_blog.py؛ لا ننشر نسخة مباشرة منه،
            # ولا نمحو النسخة المنشورة سابقًا.
            print(f"  ⚠️ {slug}: غير مبني في هذا التشغيل — تبقى نسخته المباشرة كما هي")
            continue
        html = transform(src.read_text(encoding="utf-8"), slug)
        verify(html, slug)
        dest = site / "ar" / slug
        dest.mkdir(parents=True, exist_ok=True)
        (dest / "index.html").write_text(html, encoding="utf-8")
        # لا ننسخ صور المقال: روابطها مطلقة تحت /blog/ar/<slug>/ وتبقى هناك.
        done.append(slug)
        print(f"  ✅ {slug} → /ar/{slug}/")
    return done


def main() -> int:
    if len(sys.argv) != 3:
        print(__doc__)
        return 1
    public, site = Path(sys.argv[1]), Path(sys.argv[2])
    if not (public / "ar").is_dir() or not site.is_dir():
        print("  مسار غير صالح")
        return 1
    try:
        done = publish(public, site)
    except DirectError as e:
        print(f"  ❌ {e}")
        return 1
    print(f"  المقالات المباشرة: {len(done)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
