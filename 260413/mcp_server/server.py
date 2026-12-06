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


def skill_directory(name: str) -> Path | None:
    entry = Path(name)
    if entry.parts != (name,) or name == "..":
        return None
    root = SKILLS_DIR.resolve()
    try:
        directory = (root / entry).resolve(strict=True)
    except (OSError, RuntimeError, ValueError):
        return None
    if directory != root and directory.is_relative_to(root) and directory.is_dir():
        return directory
    return None


def local_file(directory: Path, path: Path) -> Path | None:
    if path.is_absolute() or ".." in path.parts:
        return None
    try:
        target = (directory / path).resolve(strict=True)
    except (OSError, RuntimeError, ValueError):
        return None
    if target.is_relative_to(directory) and target.is_file():
        return target
    return None


@mcp.tool()
def list_skills() -> str:
    """
    ~/.claude/skills/ にインストール済みのSkillの一覧を返す。
    各Skillのディレクトリ名と、その中に含まれるファイル名を表示する。
    """
    if not SKILLS_DIR.exists():
        return "skills ディレクトリが見つかりません: ~/.claude/skills/"

    skills = sorted(SKILLS_DIR.iterdir())
    if not skills:
        return "インストール済みのSkillはありません。"

    lines = ["インストール済みのSkill一覧:\n"]
    for skill_path in skills:
        if skill_path.is_dir():
            files = [f.name for f in sorted(skill_path.iterdir())]
            lines.append(f"  [{skill_path.name}]")
            for f in files:
                lines.append(f"    - {f}")
        else:
            lines.append(f"  {skill_path.name}")

    return "\n".join(lines)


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
    """指定したSkillのUTF-8ファイルを読む。file_nameの既定値はSKILL.md。"""
    directory = skill_directory(skill_name)
    if directory is None:
        return f"Skill '{skill_name}' が見つかりません"

    filename = file_name or "SKILL.md"
    target = local_file(directory, Path(filename))
    if target is None:
        return f"ファイル '{filename}' が '{skill_name}' に見つかりません"

    try:
        return target.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return f"ファイル '{filename}' をUTF-8で読み込めません"


if __name__ == "__main__":
    # stdio モード：Claude Code の MCP 設定から呼び出される標準的な起動方法
    mcp.run(transport="stdio")
