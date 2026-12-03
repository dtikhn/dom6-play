from dom_adapter.binio import checksum as cks

from .conftest import FIXTURES


def test_known_vector_pretender():
    d = (FIXTURES / "newlords" / "modnat_202_11.2h").read_bytes()
    assert cks.stored(d) == 0xCEF9   # 0x7AFC before the serial scrub (plan 22)
    assert cks.checksum(d[:-2]) == 0xCEF9   # 0x7AFC before the serial scrub (plan 22)


def test_all_fixtures_verify(save_file):
    d = save_file.read_bytes()
    if save_file.name == "ftherlnd":
        assert cks.stored(d) == 0
    else:
        assert cks.verify(d), save_file


def test_bit_flip_detected():
    d = bytearray((FIXTURES / "newlords" / "modnat_202_11.2h").read_bytes())
    d[100] ^= 0x01
    assert not cks.verify(bytes(d))
