import argparse
from pathlib import Path

from .documents import chunks_from
from .search import DEFAULT_INDEX, Search, build


def main() -> None:
    parser = argparse.ArgumentParser(description="ローカル文書検索")
    parser.add_argument("--db", type=Path, default=DEFAULT_INDEX)
    commands = parser.add_subparsers(dest="command", required=True)
    index = commands.add_parser("index")
    index.add_argument("directory", type=Path)
    index.add_argument("--size", type=int, default=500)
    index.add_argument("--overlap", type=int, default=50)
    index.add_argument("--strategy", choices=("recursive", "fixed"), default="recursive")
    serve = commands.add_parser("serve")
    serve.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    try:
        if args.command == "index":
            generation = build(args.db, chunks_from(args.directory, args.size, args.overlap, args.strategy))
            print(f"インデックスを保存しました ({generation})")
        else:
            import uvicorn

            from .api import create_app

            uvicorn.run(create_app(Search(args.db)), host="127.0.0.1", port=args.port)
    except (ValueError, OSError) as exc:
        parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
