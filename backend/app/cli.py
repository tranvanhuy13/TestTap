import argparse
import json
import time
from pathlib import Path

from .db.database import Base, database
from .exams.importer import content_hash, publish
from .exams.service import expire_attempts


def main():
    parser = argparse.ArgumentParser(description="Công cụ nội bộ TestTap")
    parser.add_argument("command", choices=["init-db", "migrate", "withdraw-exam", "withdraw-list", "hash", "publish", "publish-dir", "expire", "worker", "cleanup-guests"])
    parser.add_argument("file", nargs="?")
    parser.add_argument("--apply", action="store_true", help="Execute guest cleanup; default is dry-run")
    parser.add_argument("--batch-size", type=int, default=100)
    parser.add_argument("--after", help="Continue after next_cursor from the previous batch")
    args = parser.parse_args()
    if args.command == "withdraw-exam" and not args.file:
        parser.error("Cần ID đề cần gỡ.")
    if args.command == "withdraw-list" and not args.file:
        parser.error("Cần đường dẫn file JSON danh sách ID đề cần gỡ.")
    if args.command == "publish-dir" and not args.file:
        parser.error("Cần đường dẫn thư mục chứa các package JSON nội bộ.")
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
            from .db.migrations import migrate
            migrate(engine)
        elif args.command == "withdraw-exam":
            from .exams.catalog import withdraw_exam
            with factory.begin() as session:
                withdraw_exam(session, args.file)
            print("Đã gỡ đề khỏi thư viện; giữ nguyên lịch sử lượt làm.")
        elif args.command == "withdraw-list":
            from sqlalchemy import select
            from .exams.catalog import withdraw_exam
            from .db.database import ExamVersion
            exam_ids = json.loads(Path(args.file).read_text(encoding="utf-8"))
            if not isinstance(exam_ids, list) or not all(isinstance(item, str) and item.strip() for item in exam_ids):
                raise ValueError("Danh sách gỡ đề phải là mảng chuỗi exam_id hợp lệ.")
            withdrawn, skipped = [], []
            with factory.begin() as session:
                for raw_id in exam_ids:
                    exam_id = raw_id.strip()
                    if session.scalar(select(ExamVersion.id).where(ExamVersion.exam_id == exam_id).limit(1)) is None:
                        skipped.append(exam_id)
                        continue
                    withdraw_exam(session, exam_id)
                    withdrawn.append(exam_id)
            print(json.dumps({"withdrawn": withdrawn, "skipped": skipped}, ensure_ascii=False))
        elif args.command == "publish":
            print(publish(factory, package))
        elif args.command == "publish-dir":
            paths = sorted(p for p in Path(args.file).glob("*.json") if p.name != "withdrawn.json")
            results = {}
            for path in paths:
                pkg = json.loads(path.read_text(encoding="utf-8"))
                results[pkg["exam"]["id"]] = publish(factory, pkg)
            print(json.dumps(results, ensure_ascii=False, indent=2))
        elif args.command == "expire":
            print(expire_attempts(factory, time.time()))
        elif args.command == "cleanup-guests":
            from .db.retention import cleanup_guests
            print(json.dumps(cleanup_guests(factory, time.time(), apply=args.apply,
                                           batch_size=args.batch_size, after=args.after)))
        else:
            while True:
                expire_attempts(factory, time.time())
                time.sleep(5)
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
