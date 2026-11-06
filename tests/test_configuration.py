import copy

import numpy as np
import pytest

from condenserlab.cad.drawings import drawing
from condenserlab.cfd.case import generate
from condenserlab.config import design_names, digest, load_design, shroud_profile, validate


@pytest.mark.parametrize("name", design_names())
def test_four_design_geometry_and_contour(name):
    c = load_design(name)
    x, r = shroud_profile(c)
    assert np.all(np.diff(x) > 0)
    assert np.all(np.diff(r) <= 1e-10)
    assert x[-1] == 0.4
    assert r[-1] == pytest.approx(0.152)
    assert (x[0], r[0]) == pytest.approx(
        (
            0.28,
            0.152
            + c["shroud"]["inlet_extra_radius_m"]
            + c["shroud"]["lip_radius_m"]
            * (1 - np.cos(np.deg2rad(c["shroud"].get("lip_sweep_degrees", 90)))),
        )
    )


@pytest.mark.parametrize(
    "section,key,value",
    [
        ("shroud", "tip_clearance_m", -0.001),
        ("shroud", "lip_radius_m", 0.1),
        ("shroud", "length_m", 0.39),
        ("shroud", "inlet_extra_radius_m", 0.1),
        ("fan", "efficiency", 1.1),
        ("core", "width_m", 0.1),
        ("enclosure", "wall_m", 0.3),
        ("enclosure", "height_m", float("nan")),
        ("resistance", "ua_flow_exponent", -1),
        ("resistance", "ua_reference_w_per_k", 0),
    ],
)
def test_invalid_configuration_rejected(cfg, section, key, value):
    c = copy.deepcopy(cfg)
    c[section][key] = value
    with pytest.raises(ValueError):
        validate(c)


def test_unknown_design_and_fan_table(cfg):
    with pytest.raises(ValueError):
        load_design("imaginary")
    cfg["fan_table"][2][1] = 200
    with pytest.raises(ValueError):
        validate(cfg)


def test_all_case_meshes_and_drawing(tmp_path):
    for name in design_names():
        c = load_design(name)
        for level in c["cfd"]["levels"]:
            case = tmp_path / name / level
            generate(c, case, level)
            assert "DarcyForchheimer" in (case / "constant/porosityProperties").read_text()
            assert "type fixedValue" in (case / "0/p").read_text()
            assert "FoamFile" in (case / "system/blockMeshDict").read_text()
        drawing(c, tmp_path / name / "drawing.svg")
        assert "<svg" in (tmp_path / name / "drawing.svg").read_text()


def test_digest_detects_configuration_changes(cfg):
    h = digest(cfg)
    cfg["shroud"]["length_m"] += 0.001
    assert h != digest(cfg)


def test_realizable_ke_sensitivity_case_is_explicit(cfg, tmp_path):
    c = copy.deepcopy(cfg)
    c["cfd"]["turbulence_model"] = "realizableKE"
    validate(c)
    generate(c, tmp_path, "coarse")
    assert "realizableKE" in (tmp_path / "constant/turbulenceProperties").read_text()
    text = (tmp_path / "0/epsilon").read_text()
    assert "[0 2 -3 0 0 0 0]" in text
    assert "0.0010125" in text
    assert "epsilonWallFunction" in text
    assert not (tmp_path / "0/omega").exists()
    assert "div(phi,epsilon)" in (tmp_path / "system/fvSchemes").read_text()


def test_simple_foam_uses_one_porous_source(cfg, tmp_path):
    from condenserlab.cfd.case import generate
    from condenserlab.config import validate

    cfg["cfd"]["solver"] = "simpleFoam"
    cfg["cfd"]["porosity_treatment"] = "fv_options"
    validate(cfg)
    generate(cfg, tmp_path, "coarse")
    assert "explicitPorositySource" in (tmp_path / "constant/fvOptions").read_text()
    assert "DarcyForchheimerCoeffs" not in (tmp_path / "constant/porosityProperties").read_text()
    assert "application simpleFoam" in (tmp_path / "system/controlDict").read_text()
    cfg["cfd"]["porosity_treatment"] = "native_explicit"
    with pytest.raises(ValueError, match="formulation"):
        validate(cfg)


def test_elliptical_entry_preserves_mounting_bore_and_shroud_extent(cfg):
    import numpy as np

    from condenserlab.config import shroud_profile, validate

    cfg["shroud"].update(
        lip_radius_m=0.012, lip_axial_radius_m=0.050, lip_sweep_degrees=45.0, lip_segments=4
    )
    validate(cfg)
    x, radius = shroud_profile(cfg)
    assert x[0] == pytest.approx(0.280)
    assert x[-1] == pytest.approx(0.400)
    assert np.all(np.diff(x) > 0)
    assert radius[-1] == pytest.approx(0.152)
    assert radius[0] == pytest.approx(0.152 + 0.012 * (1 - np.sin(np.pi / 4)))
    cfg["shroud"]["lip_axial_radius_m"] = 0.200
    with pytest.raises(ValueError, match="exceeds"):
        validate(cfg)
