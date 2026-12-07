"""Check catalog Pages URLs and repository paths from the Chromium report."""

import argparse
import concurrent.futures
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import unicodedata
from urllib.parse import unquote, urljoin, urlsplit
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[2]
class HTMLTargets(HTMLParser):
    def __init__(self):
        super().__init__()
        self.anchors = set()

    def handle_starttag(self, tag, attrs):
        for attribute, value in attrs:
            if value and (attribute == "id" or (attribute == "name" and tag == "a")):
                self.anchors.add(value)


def github_slug(heading):
    heading = heading.strip().lower().replace(" ", "-")
    return "".join(
        character for character in heading
        if character in "-_" or unicodedata.category(character)[0] in "LMN"
    )


def verify_repo(url):
    path, fragment = unquote(urlsplit(url).path), unquote(urlsplit(url).fragment)
    revision_path = re.match(r"/kenobix/Claude_practice/(?:blob|tree)/main/(.+)", path)
    if not revision_path:
        return False
    file = ROOT / revision_path.group(1)
    if not file.exists():
        raise ValueError(f"missing repository path {file.relative_to(ROOT)}")
    if fragment and file.suffix == ".md":
        headings = re.findall(r"^#{1,6}\s+(.+?)\s*$", file.read_text(), re.MULTILINE)
        if fragment not in {github_slug(heading) for heading in headings}:
            raise ValueError(f"missing Markdown heading {fragment}")
    return True


def verify_http(url):
    address, _, fragment = url.partition("#")
    binary = urlsplit(address).path.lower().endswith((".mp4", ".png", ".svg"))
    if binary:
        response = urlopen(Request(address, headers={"Range": "bytes=0-8191"}), timeout=20)
    else:
        response = urlopen(address, timeout=20)
    with response:
        resolved = response.geturl()
        if fragment and response.headers.get_content_type() == "text/html":
            targets = HTMLTargets()
            targets.feed(response.read().decode("utf-8", errors="replace"))
            if unquote(fragment) not in targets.anchors:
                raise ValueError(f"missing HTML anchor {unquote(fragment)} ({resolved})")
        return {"status": response.status, "resolved": resolved}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--browser-report", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--before-deploy", action="store_true", help="skip the new portfolio URL on the public site")
    args = parser.parse_args()
    catalog = json.loads((ROOT / "docs" / "project-catalog.json").read_text())
    base = catalog["pages_base_url"]
    pages = {
        urljoin(base, item["path"])
        for key, page in catalog["pages"].items()
        if not args.before_deploy or key != "portfolio"
        for item in [page, *page.get("links", [])]
    }
    if args.browser_report:
        destinations = json.loads(args.browser_report.read_text())["checks"]["detailLinks"]
        for link in destinations:
            if link.startswith("https://github.com/kenobix"):
                if not verify_repo(link):
                    pages.add(link)
            elif link.startswith(base):
                pages.add(link)

    def run(url):
        try:
            return url, verify_http(url)
        except (OSError, ValueError) as error:
            return url, {"error": str(error)}

    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        results = dict(pool.map(run, sorted(pages)))
    args.output.write_text(json.dumps(results, indent=2, ensure_ascii=False) + "\n")
    errors = {url: row["error"] for url, row in results.items() if "error" in row}
    for url, reason in errors.items():
        print(f"{url}: {reason}")
    print(f"HTTP links checked: {len(results)}. Failures: {len(errors)}")
    return bool(errors)


if __name__ == "__main__":
    raise SystemExit(main())
