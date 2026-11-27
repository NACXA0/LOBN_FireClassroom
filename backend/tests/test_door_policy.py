from app.models import Store
from app.services import door_policy as door_pol


def test_default_gate_tap_inner_sense():
    s = Store(has_gate=True, has_inner=True, gate_tap=True, gate_sense=False, inner_tap=False, inner_sense=True)
    p = door_pol.store_door_policy(s)
    assert p["tap_targets"] == ["gate"]
    assert p["inner"]["sense_only"] is True
    assert p["inner"]["face_pulses"] is True
    assert p["gate"]["face_pulses"] is False


def test_and_mode_records_only():
    s = Store(
        has_gate=True,
        has_inner=True,
        gate_tap=True,
        gate_sense=True,
        gate_op="and",
        inner_tap=False,
        inner_sense=False,
    )
    g = door_pol.door_cfg(s, "gate")
    assert g["and_mode"] is True
    assert g["face_records_only"] is True
    assert g["face_pulses"] is False
    assert g["show_button"] is True


def test_or_mode_both_paths():
    s = Store(has_gate=True, gate_tap=True, gate_sense=True, gate_op="or", has_inner=False)
    g = door_pol.door_cfg(s, "gate")
    assert g["or_mode"] is True
    assert g["face_pulses"] is True
    assert g["show_button"] is True
