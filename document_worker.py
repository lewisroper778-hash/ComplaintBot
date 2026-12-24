"""Resource-limited PDF extraction helper (first ten pages, text only)."""
import os
import resource
import subprocess
import sys
import tempfile
from pathlib import Path

def main():
    resource.setrlimit(resource.RLIMIT_AS, (256*1024*1024, 256*1024*1024))
    resource.setrlimit(resource.RLIMIT_CPU, (12, 12))
    resource.setrlimit(resource.RLIMIT_FSIZE, (256*1024,256*1024))
    raw = sys.stdin.buffer.read(4*1024*1024+1)
    if not raw.startswith(b"%PDF-") or len(raw)>4*1024*1024:
        return 2
    # File-size limit is for extracted output, so feed input over stdin.
    with tempfile.TemporaryDirectory(prefix="dave-doc-") as tmp:
        target=Path(tmp)/"text.txt"
        result=subprocess.run(["pdftotext","-f","1","-l","10","-nopgbrk","-enc","UTF-8","-",str(target)],
                              input=raw, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10)
        if result.returncode:
            return 2
        sys.stdout.buffer.write(target.read_bytes()[:16000])
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
