import pytest
from rest_framework.exceptions import ValidationError

from apps.game_ops.ports import calculate_port_block


def test_calculate_port_block_skips_overlaps_and_keeps_offsets():
    rule = {"start": 20000, "end": 20059, "blockSize": 20, "offsets": {"login.port": 1}}
    assert calculate_port_block(rule, [(20003, 20003), (20023, 20027)]) == {
        "start": 20040,
        "end": 20059,
        "ports": {"login.port": 20041},
    }


def test_calculate_port_block_rejects_exhausted_range():
    rule = {"start": 20000, "end": 20019, "blockSize": 20, "offsets": {"login.port": 1}}
    with pytest.raises(ValidationError):
        calculate_port_block(rule, [(20003, 20003)])
