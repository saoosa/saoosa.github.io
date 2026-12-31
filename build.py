"""Mirror lin's published edition using anonymous, read-only HTTP requests."""
import hashlib
import json
import os
import re
import time
import sys
import tempfile
import uuid
from concurrent.futures import ThreadPoolExecutor
from html import escape
from html.parser import HTMLParser
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import unquote, urljoin, urlsplit
from urllib.request import build_opener, HTTPRedirectHandler, Request
from xml.etree import ElementTree

SOURCE = "https://lin-learning-notes.memorablebarn257.chatgpt.site"
TARGET = "https://saoosa.github.io"
PROFILE = SOURCE + "/admin/#profile"
PROFILE_REDIRECT = f'<meta http-equiv="refresh" content="0;url={PROFILE}">'
CACHE_ROBOTS = '<meta name="robots" content="noindex,follow">'
OUT = Path("_site")
FIXED = {
    "/", "/archives/", "/search/", "/tags/", "/faq/", "/404.html",
    "/robots.txt", "/sitemap.xml", "/index.json", "/index.xml",
    "/posts/", "/posts/index.xml", "/assets/lin.css", "/assets/blog.js",
    "/images/vectors.svg", "/images/queue.svg", "/favicon.svg",
    "/licenses/Feather.txt", "/licenses/PaperMod.txt",
}
DYNAMIC = re.compile(r"/(?:posts/[\w-]+/|(?:posts/)?page/\d+/|tags/[\w#+-]+/(?:page/\d+/|index\.xml)?)")
IMAGE = re.compile(r"/media/[0-9a-f-]{36}\.(?:jpg|gif|webp|png)")


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def read(url, expected):
    for attempt in range(3):
        try:
            request = Request(url, headers={"User-Agent": "lin-pages/2.0 (public blog publisher)",
                                            "Cache-Control": "no-cache"})
            with build_opener(NoRedirect).open(request, timeout=28) as response:
                if response.status != 200 or not response.headers.get_content_type().startswith(expected):
                    raise ValueError("Unexpected response type for public resource")
                data = response.read(48 * 1024 * 1024 + 1)
                if not data or len(data) > 48 * 1024 * 1024:
                    raise ValueError("Invalid public resource size")
                return data
        except (URLError, TimeoutError) as error:
            if attempt == 2 or isinstance(error, HTTPError) and error.code in (404, 409):
                raise
            time.sleep(2 ** (attempt + 1))


class EditionChanged(Exception):
    pass


def public_data(query=""):
    url = SOURCE + "/published.json" + (query or "?check=" + uuid.uuid4().hex)
    try:
        return json.loads(read(url, "application/json"))
    except HTTPError as error:
        if error.code == 409:
            raise EditionChanged() from error
        raise


def deployed():
    return json.loads(read(TARGET + "/version.json?check=" + uuid.uuid4().hex, "application/json"))


class Images(HTMLParser):
    def __init__(self):
        super().__init__()
        self.paths = set()

    def handle_starttag(self, tag, attrs):
        for key, value in attrs:
            if key in ("src", "href") and value:
                link = urlsplit(urljoin(SOURCE + "/", value))
                if link.hostname in (urlsplit(SOURCE).hostname, urlsplit(TARGET).hostname) and IMAGE.fullmatch(link.path):
                    self.paths.add(link.path)


def write(root, path, content):
    name = unquote(path)
    if name not in FIXED and not DYNAMIC.fullmatch(name) and not IMAGE.fullmatch(name):
        raise ValueError("Unexpected publication path")
    if name.endswith("/"):
        name += "index.html"
    dest = root / name[1:]
    dest.parent.mkdir(parents=True, exist_ok=True)
    with dest.open("xb") as output:
        output.write(content)


def write_admin_entry(root):
    # Keep /admin/ outside the export allowlist. Only this fixed redirect is public.
    name = ElementTree.parse(root / "index.xml").findtext("channel/title") or ""
    page = f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex,nofollow">
<meta name="referrer" content="no-referrer">
{PROFILE_REDIRECT}
<title>博客资料 | {escape(name)}</title>
<link rel="icon" href="/favicon.svg" type="image/svg+xml">
</head>
<body>
<p>正在打开博客资料。如果没有自动跳转，请<a href="{PROFILE}">进入管理后台</a>。</p>
</body>
</html>
"""
    (root / "admin").mkdir()
    (root / "admin" / "index.html").write_text(page, encoding="utf-8")


def snapshot(root, run_id):
    manifest = public_data()
    version, parts = manifest["version"], manifest["parts"]
    if not re.fullmatch("[0-9a-f]{64}", version) or not 1 <= parts <= 10000:
        raise ValueError("Invalid publication manifest")
    if os.environ.get("GITHUB_EVENT_NAME") == "schedule":
        try:
            live = deployed()
            if live["version"] == version:
                print("The public edition is up to date.")
                return None
        except (URLError, TimeoutError, ValueError, KeyError):
            pass

    # Fresh staging on every attempt. Removed articles and images never survive.
    paths, media = set(), set()
    edition_root = root / "editions" / version
    freshness = Path(__file__).with_name("freshness.js").read_text("utf-8")
    reader = None

    def batch(number):
        return public_data(f"?v={version}&part={number}")

    def copy_image(path):
        try:
            write(root, path, read(SOURCE + path, "image/"))
        except HTTPError as error:
            if error.code == 404 and public_data()["version"] != version:
                raise EditionChanged() from error
            raise

    with ThreadPoolExecutor(max_workers=3) as pool:
        for result in pool.map(batch, range(parts)):
            if result["version"] != version:
                raise EditionChanged()
            for path, text in result["files"].items():
                if path.endswith(("/", ".html")):
                    page = Images()
                    page.feed(text)
                    media.update(page.paths)
                    marker = f'<meta name="lin-edition" content="{version}">'
                    if not reader:
                        raise ValueError("Missing reader script in first public batch")
                    stamp = f'<meta name="lin-run" content="{run_id}">'
                    text = text.replace("</head>", marker + stamp + "</head>", 1)
                    text = text.replace('src="/assets/blog.js"', f'src="/assets/{reader}"', 1)
                    # Only duplicate the current edition. A versioned path avoids
                    # edges that use the same cache entry for all query strings.
                    # Recovery URLs are cache artifacts, never search destinations.
                    recovery = text.replace("</head>", CACHE_ROBOTS + "</head>", 1)
                    write(edition_root, path, recovery.encode("utf-8"))
                if path == "/assets/blog.js":
                    text += "\n" + freshness
                    reader = "reader-" + hashlib.sha256(text.encode("utf-8")).hexdigest()[:20] + ".js"
                    (root / "assets").mkdir(exist_ok=True)
                    (root / "assets" / reader).write_bytes(text.encode("utf-8"))
                write(root, path, text.encode("utf-8"))
                paths.add(path)
        if not FIXED <= paths:
            raise ValueError("Incomplete blog snapshot")
        for post in json.loads((root / "index.json").read_text("utf-8")):
            if post["permalink"] not in paths:
                raise ValueError("Missing published article")
        list(pool.map(copy_image, sorted(media)))
    if public_data()["version"] != version:
        raise EditionChanged()
    write_admin_entry(root)
    (root / "version.json").write_text(json.dumps({"version": version, "run_id": run_id}), encoding="utf-8")
    print(f"Ready to publish {len(paths)} resources and {len(media)} uploads.")
    return version


def build():
    if OUT.exists():
        raise FileExistsError("Use a clean working directory for the Pages build.")
    for attempt in range(4):
        with tempfile.TemporaryDirectory(dir=".") as staging:
            root = Path(staging) / "site"
            root.mkdir()
            try:
                version = snapshot(root, int(os.environ.get("GITHUB_RUN_ID", "0")))
            except EditionChanged:
                if attempt == 3:
                    raise
                print("Public content changed. Retrying with a clean snapshot.")
                time.sleep(2)
                continue
            if version:
                root.rename(OUT)
            return version


def verify():
    expected = os.environ["EDITION"]
    run = int(os.environ["GITHUB_RUN_ID"])
    marker = f'<meta name="lin-edition" content="{expected}">'.encode()
    for _ in range(24):
        try:
            live = deployed()
            if live["version"] == expected and live["run_id"] == run:
                home = read(TARGET + "/?check=" + uuid.uuid4().hex, "text/html")
                fresh = read(TARGET + "/editions/" + expected + "/", "text/html")
                admin = read(TARGET + "/admin/?check=" + uuid.uuid4().hex, "text/html")
                canonical = f'<link rel="canonical" href="{TARGET}/">'.encode()
                if (marker in home and marker in fresh and PROFILE_REDIRECT.encode() in admin
                        and canonical in home and canonical in fresh
                        and CACHE_ROBOTS.encode() in fresh and CACHE_ROBOTS.encode() not in home):
                    print(f"Verified canonical home, recovery copy, version and admin redirect for run {run}.")
                    return
        except (URLError, TimeoutError, ValueError, KeyError):
            pass
        time.sleep(5)
    raise RuntimeError("GitHub Pages did not serve this deployment in time.")


if __name__ == "__main__":
    if sys.argv[1:] == ["verify"]:
        verify()
        sys.exit(0)
    version = build()
    if "GITHUB_OUTPUT" in os.environ:
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as out:
            print("changed=" + str(bool(version)).lower(), file=out)
            if version:
                print("version=" + version, file=out)
