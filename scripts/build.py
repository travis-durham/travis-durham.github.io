#!/usr/bin/env python3
"""
Build script for travisdurham.com.

Scans content/photos/ for project folders or standalone image files,
optimizes thumbnails (960px) and lightbox images (2000px), and generates
data/photos.json for the static portfolio grid.

Works locally on macOS (via built-in `sips`) and on Linux/CI (via Pillow).
"""

import datetime
import hashlib
import html
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from xml.sax.saxutils import escape as xml_escape

try:
    from PIL import Image, ImageOps
    try:
        import pillow_heif
        pillow_heif.register_heif_opener()
    except ImportError:
        pass
    HAS_PIL = True
except ImportError:
    HAS_PIL = False

ROOT = Path(__file__).resolve().parent.parent
CONTENT_DIR = ROOT / "content" / "photos"
THUMBS_DIR = ROOT / "assets" / "thumbs"
FULL_DIR = ROOT / "assets" / "full"
DATA_OUT = ROOT / "data" / "photos.json"
ORDER_FILE = ROOT / "content" / "order.txt"
SITE_JSON = ROOT / "site.json"
INDEX_HTML = ROOT / "index.html"
SITEMAP_XML = ROOT / "sitemap.xml"

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".heic"}
DEFAULT_CREDIT = "Travis Durham Architect"


def slugify(text: str) -> str:
    s = re.sub(r"[^a-zA-Z0-9]+", "-", text.strip().lower()).strip("-")
    return s or "item"


def parse_project_txt(path: Path) -> dict:
    meta = {}
    if not path.exists():
        return meta
    for raw_line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or ":" not in line:
            continue
        key, val = line.split(":", 1)
        meta[key.strip().lower()] = val.strip()
    return meta


def parse_name_convention(name: str) -> dict:
    """
    Parse simple naming conventions when no project.txt is present:
      'Basin Burger House - Travis Durham Architect - 2013'
      'Basin Burger House - 2013'
      'Basin Burger House'
    """
    clean = re.sub(r"^\d+[-_.\s]+", "", name).strip()
    parts = [p.strip() for p in re.split(r"\s+--\s+|\s+-\s+", clean) if p.strip()]
    building = clean.replace("-", " ").replace("_", " ").title()
    credit = DEFAULT_CREDIT
    year = ""

    if len(parts) >= 3:
        building, credit, year = parts[0], parts[1], parts[2]
    elif len(parts) == 2:
        building = parts[0]
        if re.fullmatch(r"(19|20)\d{2}", parts[1]):
            year = parts[1]
        else:
            credit = parts[1]
    elif len(parts) == 1:
        # Preserve original capitalization if mixed-case, otherwise title-case
        p = parts[0].replace("_", " ")
        building = p if any(c.isupper() for c in p) else p.replace("-", " ").title()

    return {"building": building, "credit": credit, "year": year}


def get_image_dimensions(path: Path) -> tuple[int, int]:
    if HAS_PIL:
        with Image.open(path) as im:
            im = ImageOps.exif_transpose(im)
            return im.size
    env = os.environ.copy()
    env["TMPDIR"] = "/tmp"
    r = subprocess.run(
        ["sips", "-g", "pixelWidth", "-g", "pixelHeight", str(path)],
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )
    w = int([l for l in r.stdout.splitlines() if "pixelWidth" in l][0].split()[-1])
    h = int([l for l in r.stdout.splitlines() if "pixelHeight" in l][0].split()[-1])
    return w, h


def optimize_image(src: Path, dest: Path, max_dim: int, quality: int) -> tuple[int, int]:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if HAS_PIL:
        with Image.open(src) as im:
            im = ImageOps.exif_transpose(im)
            if im.mode in ("RGBA", "LA", "P"):
                bg = Image.new("RGB", im.size, (255, 255, 255))
                if im.mode == "P":
                    im = im.convert("RGBA")
                bg.paste(im, mask=im.split()[-1] if "A" in im.mode else None)
                im = bg
            elif im.mode != "RGB":
                im = im.convert("RGB")
            im.thumbnail((max_dim, max_dim), Image.Resampling.LANCZOS)
            im.save(dest, "JPEG", quality=quality, optimize=True, progressive=True)
            return im.size
    else:
        env = os.environ.copy()
        env["TMPDIR"] = "/tmp"
        w, h = get_image_dimensions(src)
        cmd = ["sips", "-s", "format", "jpeg", "-s", "formatOptions", str(quality)]
        if max(w, h) > max_dim:
            cmd.extend(["-Z", str(max_dim)])
        cmd.extend([str(src), "--out", str(dest)])
        subprocess.run(cmd, env=env, capture_output=True, text=True, check=True)
        return get_image_dimensions(dest)


def collect_projects() -> list[dict]:
    if not CONTENT_DIR.exists():
        return []

    projects = []

    # Optional explicit folder ordering in content/order.txt
    preferred_order = []
    if ORDER_FILE.exists():
        preferred_order = [
            line.strip()
            for line in ORDER_FILE.read_text(encoding="utf-8").splitlines()
            if line.strip() and not line.strip().startswith("#")
        ]

    # 1. Subfolder projects
    subdirs = [p for p in sorted(CONTENT_DIR.iterdir()) if p.is_dir() and not p.name.startswith(".")]
    order_map = {name: i for i, name in enumerate(preferred_order)}
    subdirs.sort(key=lambda p: (order_map.get(p.name, 9999), p.name.lower()))

    for sub in subdirs:
        imgs = sorted(
            [f for f in sub.iterdir() if f.is_file() and f.suffix.lower() in IMAGE_EXTS and not f.name.startswith(".")],
            key=lambda f: f.name.lower(),
        )
        if not imgs:
            continue
        fallback = parse_name_convention(sub.name)
        meta = parse_project_txt(sub / "project.txt")
        projects.append({
            "slug": slugify(sub.name),
            "building": meta.get("building") or meta.get("title") or fallback["building"],
            "credit": meta.get("credit") or meta.get("role") or fallback["credit"],
            "year": meta.get("year") or fallback["year"],
            "location": meta.get("location", ""),
            "description": meta.get("description", ""),
            "images": imgs,
        })

    # 2. Loose standalone photos directly inside content/photos/
    loose_imgs = sorted(
        [f for f in CONTENT_DIR.iterdir() if f.is_file() and f.suffix.lower() in IMAGE_EXTS and not f.name.startswith(".")],
        key=lambda f: f.name.lower(),
    )
    for img in loose_imgs:
        info = parse_name_convention(img.stem)
        projects.append({
            "slug": slugify(img.stem),
            "building": info["building"],
            "credit": info["credit"],
            "year": info["year"],
            "location": "",
            "description": "",
            "images": [img],
        })

    return projects


def interleave_photos(projects: list[dict]) -> list[tuple[dict, Path, int]]:
    """
    Interleave project photos round-robin so adjacent tiles in the 4-column grid
    showcase varied buildings rather than clustering identical angles together.
    """
    result = []
    max_len = max((len(p["images"]) for p in projects), default=0)
    for idx in range(max_len):
        for proj in projects:
            if idx < len(proj["images"]):
                result.append((proj, proj["images"][idx], idx + 1))
    return result


def build():
    projects = collect_projects()
    ordered_items = interleave_photos(projects)

    # Clean stale generated files while keeping freshly generated ones
    THUMBS_DIR.mkdir(parents=True, exist_ok=True)
    FULL_DIR.mkdir(parents=True, exist_ok=True)
    DATA_OUT.parent.mkdir(parents=True, exist_ok=True)

    keep_names = set()
    manifest = []

    for proj, src_path, photo_num in ordered_items:
        # Stable filename based on slug + source stem + short hash
        digest = hashlib.sha1(src_path.read_bytes()).hexdigest()[:8]
        out_name = f"{proj['slug']}-{slugify(src_path.stem)}-{digest}.jpg"
        keep_names.add(out_name)

        thumb_path = THUMBS_DIR / out_name
        full_path = FULL_DIR / out_name

        if not thumb_path.exists():
            optimize_image(src_path, thumb_path, max_dim=960, quality=84)
        if not full_path.exists():
            fw, fh = optimize_image(src_path, full_path, max_dim=2000, quality=88)
        else:
            fw, fh = get_image_dimensions(full_path)

        manifest.append({
            "id": f"{proj['slug']}-{photo_num}",
            "project": proj["slug"],
            "building": proj["building"],
            "credit": proj["credit"],
            "year": proj["year"],
            "location": proj["location"],
            "description": proj["description"],
            "thumb": f"assets/thumbs/{out_name}",
            "full": f"assets/full/{out_name}",
            "width": fw,
            "height": fh,
        })

    # Prune removed photos
    for directory in (THUMBS_DIR, FULL_DIR):
        for existing in directory.glob("*.jpg"):
            if existing.name not in keep_names:
                existing.unlink()

    DATA_OUT.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    update_seo(projects, manifest)
    print(f"Built {len(manifest)} photos across {len(projects)} projects -> {DATA_OUT}")


def replace_block(content: str, start_marker: str, end_marker: str, replacement: str) -> str:
    pattern = re.compile(
        re.escape(start_marker) + r".*?" + re.escape(end_marker),
        re.DOTALL,
    )
    return pattern.sub(lambda _: f"{start_marker}\n{replacement}\n  {end_marker}", content, count=1)


def update_seo(projects: list[dict], manifest: list[dict]):
    """Generate sitemap.xml and refresh JSON-LD, OG image, and <noscript> SEO in index.html."""
    site = json.loads(SITE_JSON.read_text(encoding="utf-8")) if SITE_JSON.exists() else {}
    domain = site.get("domain", "travisdurham.com").strip("/")
    base_url = f"https://{domain}"
    contact = site.get("contact", {})

    # 1. Generate sitemap.xml with image sitemap entries
    today = datetime.date.today().isoformat()
    img_tags = []
    for item in manifest:
        loc = xml_escape(f"{base_url}/{item['full']}")
        title_parts = [item["building"], item["credit"], item["year"]]
        title = xml_escape(" — ".join(p for p in title_parts if p))
        caption = xml_escape(item["description"]) if item.get("description") else title
        img_tags.append(
            f"    <image:image>\n"
            f"      <image:loc>{loc}</image:loc>\n"
            f"      <image:title>{title}</image:title>\n"
            f"      <image:caption>{caption}</image:caption>\n"
            f"    </image:image>"
        )

    sitemap = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"\n'
        '        xmlns:image="http://www.google.com/schemas/sitemap-image/1.1">\n'
        "  <url>\n"
        f"    <loc>{base_url}/</loc>\n"
        f"    <lastmod>{today}</lastmod>\n"
        "    <changefreq>weekly</changefreq>\n"
        "    <priority>1.0</priority>\n"
        + "\n".join(img_tags)
        + "\n  </url>\n"
        "</urlset>\n"
    )
    SITEMAP_XML.write_text(sitemap, encoding="utf-8")

    if not INDEX_HTML.exists():
        return

    index_text = INDEX_HTML.read_text(encoding="utf-8")

    # 2. OG / Twitter hero image (first portfolio image)
    hero_url = f"{base_url}/{manifest[0]['full']}" if manifest else f"{base_url}/assets/logo.png"
    og_block = (
        f'  <meta property="og:image" content="{html.escape(hero_url)}">\n'
        f'  <meta name="twitter:image" content="{html.escape(hero_url)}">'
    )
    index_text = replace_block(index_text, "<!-- OG_IMAGE_START -->", "<!-- OG_IMAGE_END -->", og_block)

    # 3. JSON-LD Architect + ImageGallery structured data
    contact_points = []
    if contact.get("phone"):
        contact_points.append({
            "@type": "ContactPoint",
            "telephone": f"+1-{contact['phone'].replace('.', '-')}",
            "contactType": "office",
        })
    if contact.get("mobile"):
        contact_points.append({
            "@type": "ContactPoint",
            "telephone": f"+1-{contact['mobile'].replace('.', '-')}",
            "contactType": "mobile",
        })

    # Deduplicate project summary entries for structured data
    seen_proj = set()
    works = []
    for item in manifest:
        if item["project"] in seen_proj:
            continue
        seen_proj.add(item["project"])
        work = {
            "@type": "CreativeWork",
            "name": item["building"],
            "creator": item["credit"] or site.get("firm", "Travis Durham Architect"),
            "image": f"{base_url}/{item['full']}",
        }
        if item.get("year"):
            work["dateCreated"] = item["year"]
        if item.get("description"):
            work["description"] = item["description"]
        works.append(work)

    schema = {
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": ["Architect", "LocalBusiness"],
                "@id": f"{base_url}/#firm",
                "name": site.get("firm", "Travis Durham Architect"),
                "url": f"{base_url}/",
                "logo": f"{base_url}/{site.get('logo', 'assets/logo.png')}",
                "image": hero_url,
                "description": (
                    "Architecture studio in Midland, Texas designing commercial, civic, "
                    "educational, ranch, and residential buildings across West Texas."
                ),
                "email": contact.get("email", ""),
                "telephone": f"+1-{contact['phone'].replace('.', '-')}" if contact.get("phone") else "",
                "faxNumber": f"+1-{contact['fax'].replace('.', '-')}" if contact.get("fax") else "",
                "address": {
                    "@type": "PostalAddress",
                    "streetAddress": contact.get("addressLine1", "1306 G West Wall Street"),
                    "addressLocality": "Midland",
                    "addressRegion": "TX",
                    "postalCode": "79701",
                    "addressCountry": "US",
                },
                "areaServed": ["Midland, TX", "Odessa, TX", "Permian Basin", "West Texas"],
                "contactPoint": contact_points,
            },
            {
                "@type": "CollectionPage",
                "@id": f"{base_url}/#portfolio",
                "name": "Selected Works — Travis Durham Architect",
                "url": f"{base_url}/",
                "about": {"@id": f"{base_url}/#firm"},
                "hasPart": works,
            },
        ],
    }

    jsonld_block = (
        '  <script type="application/ld+json">\n'
        + json.dumps(schema, indent=2, ensure_ascii=False)
        + "\n  </script>"
    )
    index_text = replace_block(index_text, "<!-- SEO_JSONLD_START -->", "<!-- SEO_JSONLD_END -->", jsonld_block)

    # 4. Semantic <noscript> gallery for non-JS crawlers / fallback
    ns_items = []
    for item in manifest:
        caption = " — ".join(p for p in [item["building"], item["credit"], item["year"]] if p)
        ns_items.append(
            f'          <figure><img src="{html.escape(item["thumb"])}" alt="{html.escape(item["building"])}">'
            f'<figcaption>{html.escape(caption)}</figcaption></figure>'
        )
    noscript_block = (
        "      <noscript>\n"
        '        <div class="photo-grid">\n'
        + "\n".join(ns_items)
        + "\n        </div>\n"
        "      </noscript>"
    )
    index_text = replace_block(index_text, "<!-- SEO_NOSCRIPT_START -->", "<!-- SEO_NOSCRIPT_END -->", noscript_block)

    INDEX_HTML.write_text(index_text, encoding="utf-8")


if __name__ == "__main__":
    build()
