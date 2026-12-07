"""Regenerate the project and Pages listings in the repository README."""

import argparse
import datetime
import json
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[2]


def unique_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON key: {key}")
        result[key] = value
    return result


def validate_catalog(catalog):
    projects = catalog["projects"]
    categories = catalog["categories"]
    statuses = catalog["statuses"]
    pages = catalog["pages"]
    page_categories = catalog["page_categories"]
    base = urlsplit(catalog["pages_base_url"])
    if catalog["schema_version"] != 1:
        raise ValueError("Unsupported catalog schema version")
    if not re.fullmatch(r"[0-9a-f]{40}", catalog["reviewed_main_sha"]):
        raise ValueError("reviewed_main_sha must be a full Git SHA")
    reviewed_date = catalog["reviewed_main_date"]
    if datetime.date.fromisoformat(reviewed_date).isoformat() != reviewed_date:
        raise ValueError("reviewed_main_date must be in YYYY-MM-DD format")
    if base.scheme != "https" or not base.netloc or not base.path.endswith("/") or base.query or base.fragment:
        raise ValueError("pages_base_url must be an HTTPS directory URL")

    for key, project in projects.items():
        date = project["date"]
        if not re.fullmatch(r"[0-9]{6}", date) or not (ROOT / date).is_dir():
            raise ValueError(f"{key}: invalid or missing directory {date}")
        if project["category"] not in categories or project["status"] not in statuses:
            raise ValueError(f"{key}: unknown category or status")
        for field in ("name", "summary"):
            if not all(project[field][language].strip() for language in ("ja", "en")):
                raise ValueError(f"{key}: {field} must contain Japanese and English text")
        if bool(project.get("validation")) != bool(project.get("validation_en", "").strip()):
            raise ValueError(f"{key}: validation must contain Japanese and English text")
        if project.get("featured") and not all(project.get(field) for field in ("implementation", "validation", "evidence")):
            raise ValueError(f"{key}: a featured project needs implementation, validation and evidence")
        for field in ("documentation", "implementation", "evidence"):
            if field not in project:
                continue
            link = urlsplit(project[field])
            if field == "evidence" and link.scheme == "https" and link.netloc:
                continue
            if link.scheme or link.netloc or not link.path or link.path.startswith("/") or ".." in Path(link.path).parts:
                raise ValueError(f"{key}: expected a repository-relative {field} path")
            if not (ROOT / link.path).exists():
                raise ValueError(f"{key}: missing repository link {project[field]}")

    paths = set()
    for key, page in pages.items():
        if page["category"] not in page_categories or ("project" in page and page["project"] not in projects):
            raise ValueError(f"{key}: unknown page category or project")
        if "featured_label" in page and not projects.get(page.get("project"), {}).get("featured"):
            raise ValueError(f"{key}: featured_label requires a featured project")
        if not all(page[field].strip() for field in ("description", "description_en")):
            raise ValueError(f"{key}: descriptions must contain Japanese and English text")
        for item in (page, *page.get("links", [])):
            if not all(item[field].strip() for field in ("title", "title_en")):
                raise ValueError(f"{key}: link titles must contain Japanese and English text")
            path = item["path"]
            url = urlsplit(path)
            if url.scheme or url.netloc or path.startswith("/") or ".." in Path(url.path).parts:
                raise ValueError(f"{key}: expected a Pages-relative path")
            if path in paths:
                raise ValueError(f"{key}: duplicate Pages path {path}")
            paths.add(path)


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
