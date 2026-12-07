"""Regenerate the project and Pages listings in the repository README."""

import argparse
import datetime
import json
import re
import sys
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[2]
PAGES_BASE = "https://kenobix.github.io/Claude_practice/"
DATED_DIRECTORY = re.compile(r"[0-9]{6}")
FENCED_BLOCK = re.compile(
    r"^ {0,3}(?P<fence>(?P<marker>`|~)(?P=marker){2,})[^\n]*\n"
    r".*?(?:^ {0,3}(?P=fence)(?P=marker)*[ \t]*$|\Z)",
    re.MULTILINE | re.DOTALL,
)


def unique_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON key: {key}")
        result[key] = value
    return result


def require_text(record, field, context):
    value = record.get(field)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{context}: {field} must be non-empty text")
    return value


def split_link(value, context):
    if any(character.isspace() or character in "<>()" for character in value):
        raise ValueError(f"{context}: encode spaces and delimiters in link {value!r}")
    return urlsplit(value)


def relative_target(value, context, *, allow_root=False):
    url = split_link(value, context)
    path = unquote(url.path)
    if (
        url.scheme or url.netloc or path.startswith("/") or "//" in path
        or "\\" in path or any(part in {".", ".."} for part in path.split("/"))
        or (not path and not (allow_root and value == ""))
    ):
        raise ValueError(f"{context}: expected a repository-relative path, got {value!r}")
    target = ROOT / path
    if not target.resolve().is_relative_to(ROOT):
        raise ValueError(f"{context}: target is outside the repository")
    return target


def validate_pages_target(value, context):
    target = relative_target(value, context, allow_root=True)
    path = unquote(urlsplit(value).path)
    if not path or path.endswith("/"):
        candidates = [target / name for name in ("index.html", "index.md", "README.md")]
    elif target.suffix == ".html":
        candidates = [target, target.with_suffix(".md")]
    else:
        candidates = [target]
    if not any(candidate.is_file() for candidate in candidates):
        raise ValueError(f"{context}: no source for Pages path {value!r}")


def validate_date_coverage(projects, readme):
    covered = {project["date"] for project in projects.values()}
    # Keep operational records in the handwritten README without listing them as products.
    for block in ("PROJECT CATALOG", "PROJECT STUDIES"):
        readme = replace_block(readme, block, "")
    readme = re.sub(r"<!--.*?-->", "", readme, flags=re.DOTALL)
    readme = FENCED_BLOCK.sub("", readme)
    for value in re.findall(r"\]\(((?:\./)?[0-9]{6}/[^\s)]*)\)", readme):
        target = relative_target(value.removeprefix("./"), "README.md")
        if target.exists():
            covered.add(target.relative_to(ROOT).parts[0])
    missing = sorted(
        entry.name for entry in ROOT.iterdir()
        if entry.is_dir() and DATED_DIRECTORY.fullmatch(entry.name) and entry.name not in covered
    )
    if missing:
        raise ValueError(f"Date directories missing from the catalog and README: {', '.join(missing)}")


def validate_catalog(catalog):
    if not isinstance(catalog, dict):
        raise ValueError("Catalog must be a JSON object")
    for field in ("projects", "categories", "statuses", "pages", "page_categories"):
        if not isinstance(catalog.get(field), dict) or not catalog[field]:
            raise ValueError(f"{field} must be a non-empty JSON object")
    projects = catalog["projects"]
    categories = catalog["categories"]
    statuses = catalog["statuses"]
    pages = catalog["pages"]
    page_categories = catalog["page_categories"]
    if type(catalog["schema_version"]) is not int or catalog["schema_version"] != 1:
        raise ValueError("Unsupported catalog schema version")
    if not re.fullmatch(r"[0-9a-f]{40}", catalog["reviewed_main_sha"]):
        raise ValueError("reviewed_main_sha must be a full Git SHA")
    reviewed_date = catalog["reviewed_main_date"]
    if datetime.date.fromisoformat(reviewed_date).isoformat() != reviewed_date:
        raise ValueError("reviewed_main_date must be in YYYY-MM-DD format")
    if catalog["pages_base_url"] != PAGES_BASE:
        raise ValueError(f"pages_base_url must be {PAGES_BASE}")

    for field in ("categories", "statuses", "page_categories"):
        for key in catalog[field]:
            require_text(catalog[field], key, field)

    for key, project in projects.items():
        if not isinstance(project, dict):
            raise ValueError(f"{key}: project must be a JSON object")
        date = require_text(project, "date", key)
        if not DATED_DIRECTORY.fullmatch(date) or not (ROOT / date).is_dir():
            raise ValueError(f"{key}: invalid or missing directory {date}")
        if project["category"] not in categories or project["status"] not in statuses:
            raise ValueError(f"{key}: unknown category or status")
        for field in ("name", "summary"):
            translations = project.get(field)
            if not isinstance(translations, dict):
                raise ValueError(f"{key}: {field} must contain Japanese and English text")
            for language in ("ja", "en"):
                require_text(translations, language, f"{key}.{field}")
        technologies = project.get("technologies")
        if not isinstance(technologies, list) or not technologies or any(
            not isinstance(technology, str) or not technology.strip() for technology in technologies
        ):
            raise ValueError(f"{key}: technologies must be a non-empty list of text values")
        if "validation" in project or "validation_en" in project:
            for field in ("validation", "validation_en"):
                require_text(project, field, key)
        if "featured" in project and not isinstance(project["featured"], bool):
            raise ValueError(f"{key}: featured must be a boolean")
        if project.get("featured") and not all(project.get(field) for field in ("implementation", "validation", "evidence")):
            raise ValueError(f"{key}: a featured project needs implementation, validation and evidence")
        require_text(project, "documentation", key)
        for field in ("documentation", "implementation", "evidence"):
            if field not in project:
                continue
            value = require_text(project, field, key)
            url = split_link(value, f"{key}.{field}")
            if field == "evidence" and url.scheme == "https" and url.hostname and url.username is None:
                continue
            if not relative_target(value, f"{key}.{field}").exists():
                raise ValueError(f"{key}: missing repository link {value}")

    paths = set()
    for key, page in pages.items():
        if not isinstance(page, dict):
            raise ValueError(f"{key}: page must be a JSON object")
        if page["category"] not in page_categories or ("project" in page and page["project"] not in projects):
            raise ValueError(f"{key}: unknown page category or project")
        if "featured_label" in page:
            require_text(page, "featured_label", key)
            if not projects.get(page.get("project"), {}).get("featured"):
                raise ValueError(f"{key}: featured_label requires a featured project")
        for field in ("description", "description_en"):
            require_text(page, field, key)
        links = page.get("links", [])
        if not isinstance(links, list) or any(not isinstance(item, dict) for item in links):
            raise ValueError(f"{key}: links must be a list of JSON objects")
        for item in (page, *links):
            for field in ("title", "title_en"):
                require_text(item, field, key)
            path = item["path"]
            if not isinstance(path, str):
                raise ValueError(f"{key}: path must be text")
            validate_pages_target(path, key)
            url = urlsplit(path)
            destination = (unquote(url.path), url.query, unquote(url.fragment))
            if destination in paths:
                raise ValueError(f"{key}: duplicate Pages path {path}")
            paths.add(destination)

    home = pages.get("home", {})
    if home.get("category") != "entry" or home.get("path") != "":
        raise ValueError("pages.home must be a site entry point at the Pages root")
    portfolio = pages.get("portfolio", {})
    path = portfolio.get("path", "")
    if portfolio.get("category") != "entry" or not path.endswith("/") or "?" in path or "#" in path:
        raise ValueError("pages.portfolio must be a site entry point at a directory URL")
    validate_pages_target(path + "project/", "portfolio project detail page")


def link(title, path):
    return f"[{title}]({path})"


def row(*cells):
    return "| " + " | ".join(cell.replace("|", r"\|") for cell in cells) + " |"


def featured_projects(catalog):
    pages_base = catalog["pages_base_url"]
    lines = [
        "## 主要プロジェクト",
        "",
        row("プロジェクト", "実装と検証の範囲", "資料"),
        row("---", "---", "---"),
    ]
    for key, project in catalog["projects"].items():
        if not project.get("featured"):
            continue
        links = [
            link("実装", project["implementation"]),
            link("技術資料", project["documentation"]),
            link("検証記録", project["evidence"]),
        ]
        links.extend(
            link(page["featured_label"], pages_base + page["path"])
            for page in catalog["pages"].values()
            if page.get("project") == key and "featured_label" in page
        )
        scope = f'{project["summary"]["ja"]}<br>{project["validation"]}'
        lines.append(row(project["name"]["ja"], scope, "・".join(links)))
    return "\n".join(lines)


def project_item(project, statuses):
    name = link(project["name"]["ja"], project["documentation"])
    details = f'{statuses[project["status"]]} · {project["date"]}'
    return f'- {name}（{details}）　{project["summary"]["ja"]}'


def technical_index(catalog):
    lines = ["## 技術分野別のプロジェクト一覧", ""]
    for category, label in catalog["categories"].items():
        if category == "learning":
            continue
        lines.extend([f"### {label}", ""])
        lines.extend(
            project_item(project, catalog["statuses"])
            for project in catalog["projects"].values()
            if project["category"] == category
        )
        lines.append("")
    return "\n".join(lines).rstrip()


def pages_index(catalog):
    base = catalog["pages_base_url"]
    lines = ["## GitHub Pages — 公開ページ一覧", ""]
    for category, label in catalog["page_categories"].items():
        lines.extend([f"### {label}", ""])
        for page in catalog["pages"].values():
            if page["category"] != category:
                continue
            title = link(page["title"], base + page["path"])
            related = "・".join(link(item["title"], base + item["path"]) for item in page.get("links", []))
            item = f'- {title}　{page["description"]}'
            if related:
                item += f" {related}"
            lines.append(item)
        lines.append("")
    return "\n".join(lines).rstrip()


def replace_block(readme, name, content):
    start = f"<!-- BEGIN {name} -->\n"
    end = f"<!-- END {name} -->"
    if readme.count(start) != 1 or readme.count(end) != 1:
        raise ValueError(f"Expected one pair of README markers for {name}")
    before, _, rest = readme.partition(start)
    if end in before:
        raise ValueError(f"README markers are out of order for {name}")
    _, _, after = rest.partition(end)
    return before + start + "\n" + content + "\n\n" + end + after


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="report stale Markdown without writing it")
    args = parser.parse_args()
    try:
        catalog_path = ROOT / "docs/project-catalog.json"
        catalog = json.loads(catalog_path.read_text(encoding="utf-8"), object_pairs_hook=unique_keys)
        validate_catalog(catalog)
        readme_path = ROOT / "README.md"
        current = readme_path.read_text(encoding="utf-8")
        validate_date_coverage(catalog["projects"], current)
        listings = "\n\n".join((featured_projects(catalog), technical_index(catalog), pages_index(catalog)))
        studies = "\n".join(
            project_item(project, catalog["statuses"])
            for project in catalog["projects"].values()
            if project["category"] == "learning"
        )
        updated = replace_block(current, "PROJECT CATALOG", listings)
        updated = replace_block(updated, "PROJECT STUDIES", studies)
        if updated != current:
            if args.check:
                print("README.md is out of sync. Run python3 docs/tools/sync_project_readme.py", file=sys.stderr)
                return 1
            readme_path.write_text(updated, encoding="utf-8")
    except (OSError, KeyError, TypeError, ValueError) as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
