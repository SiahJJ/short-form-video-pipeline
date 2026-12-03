import os
from email.parser import BytesParser
from email.policy import HTTP

from publishing.stream_upload import MultipartStream


def test_streams_in_small_blocks_with_exact_length_and_content(tmp_path):
    f = tmp_path / "clip [abc].mp4"
    data = os.urandom(3 * 1024 * 1024 + 7)
    f.write_bytes(data)
    body = MultipartStream({"aspect": "9:16", "length": "30to45"}, "file", f, "video/mp4")
    declared = len(body)
    blocks = []
    while block := body.read(8192):
        assert len(block) <= 8192
        blocks.append(block)
    raw = b"".join(blocks)
    assert len(raw) == declared
    msg = BytesParser(policy=HTTP).parsebytes(b"Content-Type: " + body.content_type.encode() + b"\r\n\r\n" + raw)
    parts = {p.get_param("name", header="content-disposition"): p for p in msg.iter_parts()}
    assert parts["aspect"].get_payload(decode=True) == b"9:16"
    assert parts["length"].get_payload(decode=True) == b"30to45"
    assert parts["file"].get_filename() == f.name
    assert parts["file"].get_payload(decode=True) == data
