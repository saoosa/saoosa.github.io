"""Mirror lin's published edition using anonymous, read-only HTTP requests."""
import json
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import unquote, urljoin, urlsplit
from urllib.request import build_opener, HTTPRedirectHandler, Request

SOURCE = "https://lin-learning-notes.memorablebarn257.chatgpt.site"
TARGET = "https://saoosa.github.io"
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
            request = Request(url, headers={"User-Agent": "lin-pages/1.0 (public blog publisher)"})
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


def public_data(query=""):
    return json.loads(read(SOURCE + "/published.json" + query, "application/json"))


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


def write(path, content):
    name = unquote(path)
    if name not in FIXED and not DYNAMIC.fullmatch(name) and not IMAGE.fullmatch(name):
        raise ValueError("Unexpected publication path")
    if name.endswith("/"):
        name += "index.html"
    dest = OUT / name[1:]
    dest.parent.mkdir(parents=True, exist_ok=True)
    with dest.open("xb") as output:
        output.write(content)


def build():
    manifest = public_data()
    version, parts = manifest["version"], manifest["parts"]
    if not re.fullmatch("[0-9a-f]{64}", version) or not 1 <= parts <= 10000:
        raise ValueError("Invalid publication manifest")
    if os.environ.get("GITHUB_EVENT_NAME") == "schedule":
        try:
            live = json.loads(read(TARGET + "/version.json", "application/json"))
            if live["version"] == version:
                print("The public edition is up to date.")
                return False
        except (URLError, TimeoutError, ValueError, KeyError):
            pass

    OUT.mkdir()
    paths, media = set(), set()

    def batch(number):
        return public_data(f"?v={version}&part={number}")

    def copy_image(path):
        write(path, read(SOURCE + path, "image/"))

    with ThreadPoolExecutor(max_workers=3) as pool:
        for result in pool.map(batch, range(parts)):
            if result["version"] != version:
                raise ValueError("The edition changed while building")
            for path, text in result["files"].items():
                if path.endswith(("/", ".html")):
                    page = Images()
                    page.feed(text)
                    media.update(page.paths)
                write(path, text.encode("utf-8"))
                paths.add(path)
        if not FIXED <= paths:
            raise ValueError("Incomplete blog snapshot")
        for post in json.loads((OUT / "index.json").read_text("utf-8")):
            if post["permalink"] not in paths:
                raise ValueError("Missing published article")
        list(pool.map(copy_image, sorted(media)))
    if public_data()["version"] != version:
        raise ValueError("The edition changed before publication")
    (OUT / "version.json").write_text(json.dumps({"version": version}), encoding="utf-8")
    print(f"Ready to publish {len(paths)} resources and {len(media)} uploads.")
    return True


if __name__ == "__main__":
    changed = build()
    if "GITHUB_OUTPUT" in os.environ:
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as out:
            print("changed=" + str(changed).lower(), file=out)
