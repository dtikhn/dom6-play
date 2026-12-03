from dom_adapter.fileformat.document import parse_document
from dom_adapter.fileformat.parsers import parse_body


def test_roundtrip_bytes_identical(save_file):
    d = save_file.read_bytes()
    doc = parse_document(d, parse_body)
    assert doc.serialize(recompute_checksum=False) == d
    assert doc.serialize(recompute_checksum=True) == d
