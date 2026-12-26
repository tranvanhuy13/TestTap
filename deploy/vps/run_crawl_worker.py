"""Run the single durable crawl/OCR queue consumer; never auto-publish."""
import os
import time
from pathlib import Path
from worker.admin_jobs import JobQueue


def main():
    queue = JobQueue(Path(os.environ.get("IMPORT_DATA_ROOT", "/var/lib/testtap")))
    while True:
        try:
            result = queue.run_one()
            if result:
                print("Crawl worker completed a queue item", flush=True)
        except Exception as error:
            # No job payload, URL, identity, credentials or exception message in logs.
            print("Crawl worker error: " + type(error).__name__, flush=True)
        time.sleep(3)


if __name__ == "__main__":
    main()
