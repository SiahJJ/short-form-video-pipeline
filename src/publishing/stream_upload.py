"""Multipart upload that never holds the file in memory.

`requests.post(files=...)` builds the whole body in RAM before sending, so a 3 GB source video commits 3+ GB at once
(on Windows with little free virtual memory: "[WinError 8] Not enough memory resources"). This object reports its
length (so Content-Length is sent) and is read in small blocks.

    body = MultipartStream({"aspect": "9:16"}, "file", path, "video/mp4")
    requests.post(url, data=body, headers={"Content-Type": body.content_type})
"""
from __future__ import annotations

import uuid
from pathlib import Path


class MultipartStream:
    def __init__(self, fields: dict, file_field: str, path: Path, mime: str = "application/octet-stream"):
        path = Path(path)
        b = uuid.uuid4().hex
        self.content_type = f"multipart/form-data; boundary={b}"
        name = path.name.replace('"', "%22").replace("\r", "").replace("\n", "")
        head = "".join(f'--{b}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n' for k, v in fields.items())
        head += (f'--{b}\r\nContent-Disposition: form-data; name="{file_field}"; filename="{name}"\r\n'
                 f"Content-Type: {mime}\r\n\r\n")
        self._head, self._tail = head.encode("utf-8"), f"\r\n--{b}--\r\n".encode("ascii")
        self._file = path.open("rb")
        self._size = path.stat().st_size
        self._stage, self._pos = 0, 0

    def __len__(self) -> int:
        return len(self._head) + self._size + len(self._tail)

    def read(self, n: int = -1) -> bytes:
        if n is None or n < 0:
            n = 1 << 20
        out = b""
        while len(out) < n and self._stage < 3:
            want = n - len(out)
            if self._stage == 1:
                chunk = self._file.read(want)
                if not chunk:
                    self._file.close()
                    self._stage, self._pos = 2, 0
                    continue
                out += chunk
            else:
                part = self._head if self._stage == 0 else self._tail
                chunk = part[self._pos:self._pos + want]
                self._pos += len(chunk)
                out += chunk
                if self._pos >= len(part):
                    self._stage, self._pos = self._stage + 1, 0
        return out

    def close(self) -> None:
        if not self._file.closed:
            self._file.close()
