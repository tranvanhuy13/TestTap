import argparse
import json
import time
from pathlib import Path

from .database import Base, database
from .importer import content_hash, publish
from .service import expire_attempts


def main():
    parser = argparse.ArgumentParser(description="Công cụ nội bộ TestTap")
    parser.add_argument("command", choices=["init-db", "migrate", "hash", "publish", "expire", "worker"])
    parser.add_argument("file", nargs="?")
    args = parser.parse_args()
    if args.command in {"hash", "publish"}:
        if not args.file:
            parser.error("Cần đường dẫn package JSON nội bộ.")
        package = json.loads(Path(args.file).read_text(encoding="utf-8"))
        if args.command == "hash":
            print(content_hash(package))
            return
    engine, factory = database()
    try:
        if args.command == "init-db":
            Base.metadata.create_all(engine)
        elif args.command == "migrate":
            from .migrations import migrate
            migrate(engine)
        elif args.command == "publish":
            print(publish(factory, package))
        elif args.command == "expire":
            print(expire_attempts(factory, time.time()))
        else:
            while True:
                expire_attempts(factory, time.time())
                time.sleep(5)
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
