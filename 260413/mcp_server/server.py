"""
Claude Skills MCP Server
========================
~/.claude/skills/ にあるSkillファイルをClaude Codeがツールとして使えるようにするMCPサーバー。

MCPの基本構造：
  - Tool   : Claude Codeが呼び出せる「関数」
  - Resource: Claude Codeが読める「データ」（今回は使わない）
  - Prompt  : 再利用できるプロンプトテンプレート（今回は使わない）
"""

from pathlib import Path
from mcp.server.fastmcp import FastMCP

# MCPサーバーのインスタンスを作成（引数はサーバーの名前）
mcp = FastMCP("claude-skills-server")

SKILLS_DIR = Path.home() / ".claude" / "skills"


def contained_path(directory: Path, path: Path) -> Path | None:
    if path.is_absolute() or ".." in path.parts:
        return None
    try:
        target = (directory / path).resolve(strict=True)
    except (OSError, RuntimeError, ValueError):
        return None
    return target if target.is_relative_to(directory) else None


def skill_directory(name: str) -> Path | None:
    entry = Path(name)
    if entry.parts != (name,):
        return None
    root = SKILLS_DIR.resolve()
    directory = contained_path(root, entry)
    if directory is not None and directory != root and directory.is_dir():
        return directory
    return None


def local_file(directory: Path, path: Path) -> Path | None:
    target = contained_path(directory, path)
    return target if target is not None and target.is_file() else None


@mcp.tool()
def list_skills() -> str:
    """
    ~/.claude/skills/ にインストール済みのSkillの一覧を返す。
    各Skillのディレクトリ名と、その中に含まれるファイル名を表示する。
    """
    if not SKILLS_DIR.exists():
        return "skills ディレクトリが見つかりません: ~/.claude/skills/"

    root = SKILLS_DIR.resolve()
    lines = []
    for skill_path in sorted(root.iterdir()):
        directory = skill_directory(skill_path.name)
        if directory is not None:
            lines.append(f"  [{skill_path.name}]")
            for child in sorted(directory.iterdir()):
                if contained_path(directory, Path(child.name)) is not None:
                    lines.append(f"    - {child.name}")
        elif local_file(root, Path(skill_path.name)) is not None:
            lines.append(f"  {skill_path.name}")
    if not lines:
        return "インストール済みのSkillはありません。"
    return "\n".join(["インストール済みのSkill一覧:\n", *lines])


@mcp.tool()
def list_skill_files(skill_name: str) -> str:
    """指定したSkillのファイルを、Skillディレクトリからの相対パスで一覧表示する。"""
    directory = skill_directory(skill_name)
    if directory is None:
        return f"Skill '{skill_name}' が見つかりません"

    files = []
    for path in directory.rglob("*"):
        relative = path.relative_to(directory)
        if local_file(directory, relative):
            files.append(relative.as_posix())
    return "\n".join(sorted(files)) or "ファイルが見つかりません"


@mcp.tool()
def read_skill(skill_name: str, file_name: str = "") -> str:
    """指定したSkillのUTF-8ファイルを読む。file_nameを省略すると、直下の.mdファイルを名前順で最初のものから選ぶ。"""
    directory = skill_directory(skill_name)
    if directory is None:
        return f"Skill '{skill_name}' が見つかりません"

    if file_name:
        filename = file_name
        target = local_file(directory, Path(filename))
        if target is None:
            return f"ファイル '{filename}' が '{skill_name}' に見つかりません"
    else:
        for candidate in sorted(directory.glob("*.md")):
            target = local_file(directory, Path(candidate.name))
            if target is not None:
                filename = candidate.name
                break
        else:
            return f"'{skill_name}' に .md ファイルが見つかりません。"

    try:
        return target.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return f"ファイル '{filename}' をUTF-8で読み込めません"


if __name__ == "__main__":
    # stdio モード：Claude Code の MCP 設定から呼び出される標準的な起動方法
    mcp.run(transport="stdio")
