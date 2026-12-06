from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

from anyio import fail_after
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


class SkillFilesTest(unittest.IsolatedAsyncioTestCase):
    async def test_stdio_file_discovery_and_utf8_access(self):
        with TemporaryDirectory() as sandbox:
            directory = Path(sandbox)
            skills = directory / "skills"
            example = skills / "demo"
            (example / "references").mkdir(parents=True)
            (example / "README.md").write_text("最初のファイル", encoding="utf-8")
            (skills / "readme-only").mkdir()
            (skills / "readme-only" / "README.md").write_text("READMEのみ", encoding="utf-8")
            (skills / "empty").mkdir()
            (example / "SKILL.md").write_text("試験用のSkill", encoding="utf-8")
            (example / "references" / "guide.md").write_text("手順", encoding="utf-8")
            (example / "data.bin").write_bytes(b"\xff")
            outside = directory / "fixture.md"
            outside.write_text("outside-content", encoding="utf-8")
            (example / "external.md").symlink_to(outside)
            (skills / "missing").symlink_to(directory / "missing")
            (skills / "loop").symlink_to("loop")
            (skills / "linked-outside").symlink_to(directory, target_is_directory=True)

            parameters = StdioServerParameters(
                command=sys.executable,
                args=[
                    "-c", "from pathlib import Path; import sys, server; "
                    "server.SKILLS_DIR = Path(sys.argv[1]); server.mcp.run(transport='stdio')",
                    str(skills),
                ],
                cwd=Path(__file__).resolve().parents[1],
            )
            with fail_after(12):
                async with stdio_client(parameters) as streams, ClientSession(*streams) as session:
                    await session.initialize()
                    tools = await session.list_tools()
                    self.assertEqual({tool.name for tool in tools.tools},
                                     {"list_skill_files", "list_skills", "read_skill"})

                    async def call(tool: str, **args: str) -> str:
                        result = await session.call_tool(tool, args)
                        self.assertFalse(result.isError, result)
                        return result.content[0].text

                    available = await call("list_skills")
                    self.assertIn("  [demo]\n    - README.md\n    - SKILL.md", available)
                    self.assertNotIn("linked-outside", available)
                    self.assertNotIn("external.md", available)
                    files = await call("list_skill_files", skill_name="demo")
                    self.assertEqual(files.splitlines(), ["README.md", "SKILL.md", "data.bin", "references/guide.md"])
                    self.assertEqual(await call("read_skill", skill_name="demo"), "最初のファイル")
                    self.assertEqual(await call("read_skill", skill_name="readme-only"), "READMEのみ")
                    self.assertEqual(await call("read_skill", skill_name="demo", file_name="SKILL.md"), "試験用のSkill")
                    self.assertIn(".md ファイルが見つかりません", await call("read_skill", skill_name="empty"))
                    guide = await call("read_skill", skill_name="demo", file_name="references/guide.md")
                    self.assertEqual(guide, "手順")

                    for path in ("../fixture.md", str(outside), "external.md"):
                        blocked = await call("read_skill", skill_name="demo", file_name=path)
                        self.assertIn("見つかりません", blocked)
                        self.assertNotIn("outside-content", blocked)
                    binary = await call("read_skill", skill_name="demo", file_name="data.bin")
                    self.assertIn("UTF-8で読み込めません", binary)
                    for name in ("..", "loop"):
                        self.assertIn("見つかりません", await call("list_skill_files", skill_name=name))


if __name__ == "__main__":
    unittest.main()
