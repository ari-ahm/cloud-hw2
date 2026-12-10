"""Run six 200-join batches with drains and invalid requests."""

import argparse
import json
import subprocess
import sys
from pathlib import Path
from time import monotonic, sleep
from urllib.error import HTTPError
from urllib.request import Request, urlopen


def check_invalid_join(base):
    request = Request(
        base + "/join", b'{"name":""}', headers={"Content-Type": "application/json"}
    )
    try:
        with urlopen(request, timeout=5) as response:
            raise RuntimeError(f"Invalid join returned HTTP {response.status}")
    except HTTPError as error:
        if error.code != 400 or error.read() != b"invalid name":
            raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:18085")
    base = parser.parse_args().url.rstrip("/")
    join_script = Path(__file__).with_name("concurrent_join.py")
    started = monotonic()
    for batch in range(6):
        sleep(max(0, started + 25 * batch - monotonic()))
        result = subprocess.run(
            [sys.executable, str(join_script), "--url", base, "--drain"],
            capture_output=True, text=True,
        )
        if result.returncode:
            sys.exit(result.stdout or result.stderr)
        report = json.loads(result.stdout)
        for _ in range(10):
            check_invalid_join(base)
        print(
            f"Batch {batch + 1}: {report['successful']}/{report['sent']} joined, "
            f"{report['taken']} drained, 10 rejected (HTTP 400)", flush=True,
        )
    print(f"Duration: {monotonic() - started:.1f} s")


if __name__ == "__main__":
    main()
