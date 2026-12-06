# Skills MCPの用語集

[MCPとスキルの共通定義](../docs/engineering/glossary.md#agents)と[標準入出力](../docs/engineering/glossary.md#runtime)を参照してください。

| 用語 | Skills MCPでの意味 |
| --- | --- |
| スキルの本文と付属ファイル | スキルの指示は通常 `SKILL.md` に記述します。ここでは付属ファイルも名前を指定して読めます。ファイル名を省略すると、スキルの直下で参照を許可された `.md` ファイルのうち、最初のものを名前順で選びます。[作業記録](work_log.md) |
| ツールの契約（tool contract） | ツール名、入力、出力、拒否する条件の取り決めです。ここではスキルの本文を読む操作と、付属ファイルの一覧・読み取りを扱います。[サーバー実装](mcp_server/server.py) |
| パスの境界（path boundary） | ファイル参照を許されたディレクトリの範囲です。文字列上のパスに加え、シンボリックリンクを解決した先もスキル内に収まるよう検査します。[ファイル参照の試験](mcp_server/tests/test_skill_files.py) |
