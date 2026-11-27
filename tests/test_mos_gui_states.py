from pathlib import Path
import pytest
from klayout_power_switch_extractor.ui.dialogs import PowerSwitchExtractionDialog


def test_mos_states_do_not_turn_preparation_or_missing_capture_into_a_solution(tmp_path):
    dialog=PowerSwitchExtractionDialog()
    dialog.configure_mos_backend(tmp_path/'pilot.json',tmp_path/'backend.json',tmp_path/'results',tmp_path/'klayout.exe')
    assert dialog.mos_state=='INVALID' and dialog.last_mos_result is None
    with pytest.raises(ValueError,match='context'):dialog.run_mos_extraction()
    assert dialog.mos_state=='INVALID' and dialog.last_mos_result is None
    dialog.last_mos_result={'status':'PREPARED_NOT_EXECUTED'};dialog.mos_state='PREPARED'
    dialog.set_vgs(1.1)
    assert dialog.mos_state=='INVALID' and dialog.last_mos_result is None
    dialog.last_mos_result={};dialog.set_mos_conditions(vbs=-.2,corner='mos_ff')
    assert dialog.last_mos_result is None and dialog._mos_vbs==-.2


def test_raw_constants_from_failed_spice_parse_are_never_accepted_as_dc(tmp_path):
    from klayout_power_switch_extractor.resistance.ngspice_backend import read_ascii_operating_point
    path=tmp_path/'constants.raw';path.write_text('Plotname: constants\nFlags: complex\nNo. Points: 1\n')
    with pytest.raises(ValueError,match='not a solve'):read_ascii_operating_point(path)
