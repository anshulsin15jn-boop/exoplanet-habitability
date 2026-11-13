import numpy as np
import pandas as pd
import pytest

from src import habitable_zone as hz
from src import rocky
from src import uncertainty as u

DEFAULTS = {"radius": 0.25, "mass": 0.28, "teff": 0.033, "insolation": 0.31, "axis": 0.13,
            "star_radius": 0.21, "log_lum": 0.088}
ZERO_DEFAULTS = {name: 0.0 for name in DEFAULTS}


def make_planet(**changes):
    """An Earth twin around a Sun-like star, on the radius path, with small error bars."""
    planet = {
        "pl_name": "Test b", "rocky_path": rocky.PATH_MEASURED_RADIUS, "mass_type": "",
        "pl_rade": 1.0, "pl_radeerr1": 0.05, "pl_radeerr2": -0.05,
        "pl_bmasse": np.nan, "pl_bmasseerr1": np.nan, "pl_bmasseerr2": np.nan,
        "st_teff": 5772.0, "st_tefferr1": 50.0, "st_tefferr2": -50.0,
        "insol": 1.0, "pl_insol": 1.0, "pl_insolerr1": 0.05, "pl_insolerr2": -0.05,
        "pl_insol_reflink": "Smith et al. 2020",
        "pl_orbsmax": 1.0, "pl_orbsmaxerr1": 0.01, "pl_orbsmaxerr2": -0.01,
        "st_lum": 0.0, "st_lumerr1": 0.02, "st_lumerr2": -0.02,
        "st_rad": 1.0, "st_raderr1": 0.02, "st_raderr2": -0.02,
        "luminosity_source": "archive st_lum", "flux_method": u.FLUX_INSOLATION, "eccentricity_factor": 1.0,
    }
    planet.update(changes)
    return planet


# --- split normal draws ---------------------------------------------------------------------

def test_split_normal_keeps_the_median_and_both_sides():
    rng = np.random.default_rng(0)
    draws = u.split_normal(rng, 10.0, 2.0, 1.0, 200_000)
    assert np.median(draws) == pytest.approx(10.0, abs=0.02)
    # 84th percentile sits one upper sigma above, 16th one lower sigma below
    assert np.percentile(draws, 84.13) == pytest.approx(12.0, abs=0.03)
    assert np.percentile(draws, 15.87) == pytest.approx(9.0, abs=0.02)


def test_split_normal_accepts_negative_lower_error_like_the_archive():
    sigma_plus, sigma_minus, used_default = u.errors_or_default(2.0, 0.3, -0.1, default_fraction=0.5)
    assert (sigma_plus, sigma_minus, used_default) == (0.3, 0.1, False)


def test_split_normal_positive_redraws_impossible_values():
    rng = np.random.default_rng(1)
    draws = u.split_normal(rng, 0.5, 1.0, 1.0, 50_000, positive=True)
    assert (draws > 0).all()


def test_split_normal_is_reproducible_with_a_fixed_seed():
    first = u.split_normal(np.random.default_rng(42), 1.0, 0.1, 0.2, 100)
    second = u.split_normal(np.random.default_rng(42), 1.0, 0.1, 0.2, 100)
    assert np.array_equal(first, second)


def test_zero_errors_give_the_value_itself():
    draws = u.split_normal(np.random.default_rng(0), 3.0, 0.0, 0.0, 10)
    assert np.all(draws == 3.0)


# --- missing error bars -----------------------------------------------------------------------

@pytest.mark.parametrize("err_plus, err_minus", [(np.nan, np.nan), (0.2, np.nan), (0.0, 0.0)])
def test_missing_errors_use_the_relative_default(err_plus, err_minus):
    sigma_plus, sigma_minus, used_default = u.errors_or_default(2.0, err_plus, err_minus, default_fraction=0.25)
    assert used_default
    assert sigma_plus == sigma_minus == pytest.approx(0.5)


def test_log_quantities_use_an_absolute_default():
    sigma_plus, sigma_minus, used_default = u.errors_or_default(-1.5, np.nan, np.nan, default_absolute=0.09)
    assert used_default and sigma_plus == sigma_minus == 0.09


def test_default_fractions_is_the_requested_quantile():
    values = np.ones(10)
    errors = np.arange(1, 11) / 100  # relative errors 0.01 ... 0.10
    assert u.default_fractions(values, errors, -errors, quantile=0.5) == pytest.approx(0.055)
    assert u.default_fractions(np.array([1.0, np.nan]), np.array([0.1, 0.5]), np.array([-0.1, -0.5])) == \
        pytest.approx(0.1)


def test_simulation_reports_which_errors_were_defaulted():
    planet = make_planet(st_tefferr1=np.nan, st_tefferr2=np.nan)
    result = u.simulate_planet(planet, 100, 0, DEFAULTS)
    assert result["defaulted"] == ["teff"]


# --- criteria ---------------------------------------------------------------------------------

def test_rocky_cutoffs_match_phase_2():
    radius = u.passes_rocky([1.5, 2.0, 2.01], rocky.PATH_MEASURED_RADIUS)
    mass = u.passes_rocky([4.0, 5.0, 5.1], rocky.PATH_MASS_ONLY)
    excluded = u.passes_rocky([1.0], rocky.PATH_EXCLUDED)
    assert radius.tolist() == [True, True, False]
    assert mass.tolist() == [True, True, False]
    assert excluded.tolist() == [False]


def test_hz_matches_the_k14_optimistic_flag_inside_the_model_range():
    teff = np.array([3000.0, 4500.0, 5772.0, 5772.0, 5772.0])
    flux = np.array([0.5, 1.2, 1.0, 1.9, 0.2])
    inner = hz.hz_flux_limit(teff, hz.KOPPARAPU_2014["recent_venus"], hz.KOPPARAPU_TEFF_RANGE)
    outer = hz.hz_flux_limit(teff, hz.KOPPARAPU_2014["early_mars"], hz.KOPPARAPU_TEFF_RANGE)
    expected = hz.hz_status(flux, inner, outer, teff, hz.KOPPARAPU_TEFF_RANGE) == hz.INSIDE
    assert u.passes_hz(flux, teff).tolist() == expected.tolist() == [True, True, True, False, False]


def test_hz_uses_nearest_valid_temperature_outside_the_model_range():
    # TRAPPIST-1 (2566 K) is judged with the 2600 K limits, like the flagged Phase 3 candidates
    at_edge = u.passes_hz([0.3, 1.6], [2600.0, 2600.0])
    outside = u.passes_hz([0.3, 1.6], [2566.0, 2566.0])
    assert outside.tolist() == at_edge.tolist() == [True, False]


# --- whole planets ----------------------------------------------------------------------------

def test_earth_twin_with_small_errors_almost_always_qualifies():
    result = u.simulate_planet(make_planet(), 10_000, 0, DEFAULTS)
    assert result["qualify"].mean() > 0.99


def test_planet_on_the_radius_cutoff_is_a_coin_flip():
    result = u.simulate_planet(make_planet(pl_rade=2.0, pl_radeerr1=0.2, pl_radeerr2=-0.2), 20_000, 0, DEFAULTS)
    assert result["rocky"].mean() == pytest.approx(0.5, abs=0.02)


def test_same_name_and_seed_give_identical_draws():
    first = u.simulate_planet(make_planet(pl_rade=1.9), 1000, 7, DEFAULTS)
    second = u.simulate_planet(make_planet(pl_rade=1.9), 1000, 7, DEFAULTS)
    assert np.array_equal(first["qualify"], second["qualify"])


def test_luminosity_and_orbit_method_scales_flux_as_l_over_a_squared():
    # Only the orbit has an error: S = S0 (a0 / a)^2, so a 10% wider orbit gives about 0.83 S0
    planet = make_planet(flux_method=u.FLUX_LUMINOSITY_AXIS, st_lumerr1=0.0, st_lumerr2=0.0,
                         pl_orbsmaxerr1=0.1, pl_orbsmaxerr2=-0.1, st_tefferr1=0.0, st_tefferr2=0.0)
    result = u.simulate_planet(planet, 20_000, 0, ZERO_DEFAULTS)
    # Earth stays inside unless the orbit shrinks below about 0.75 AU or grows beyond about 1.77 AU
    assert 0.99 < result["hz"].mean() <= 1.0


def test_isotropic_inclination_only_raises_minimum_masses():
    planet = make_planet(rocky_path=rocky.PATH_MASS_ONLY, mass_type="minimum", pl_rade=np.nan,
                         pl_bmasse=4.0, pl_bmasseerr1=0.2, pl_bmasseerr2=-0.2)
    plain = u.simulate_planet(planet, 20_000, 0, DEFAULTS)["rocky"].mean()
    tilted = u.simulate_planet(planet, 20_000, 0, DEFAULTS, isotropic_inclination=True)["rocky"].mean()
    true_mass = u.simulate_planet({**planet, "mass_type": "true"}, 20_000, 0, DEFAULTS,
                                  isotropic_inclination=True)["rocky"].mean()
    assert plain > 0.99
    # 4 / sin i <= 5 needs cos i <= 0.6, so about 60% of orientations
    assert tilted == pytest.approx(0.6, abs=0.02)
    assert true_mass == plain


def test_zero_errors_reproduce_the_point_estimate():
    planets = pd.DataFrame([
        make_planet(pl_name="in b"),
        make_planet(pl_name="too big b", pl_rade=2.1),
        make_planet(pl_name="too hot b", insol=2.5, pl_insol=2.5),
        make_planet(pl_name="mass b", rocky_path=rocky.PATH_MASS_ONLY, pl_bmasse=4.9),
    ])
    for column in [c for c in planets.columns if "err" in c]:
        planets[column] = 0.0
    results = pd.DataFrame(u.run_monte_carlo(planets, 5, 0, ZERO_DEFAULTS)).set_index("pl_name")
    assert results["p_qualify"].to_dict() == {"in b": 1.0, "too big b": 0.0, "too hot b": 0.0, "mass b": 1.0}


# --- choosing the flux method -----------------------------------------------------------------

def test_choose_flux_method():
    overrides = {"Override b": "from R and Teff", "Other b": "archive st_lum"}
    calculated = "<a refstr=CALCULATED_VALUE>Calculated Value</a>"
    assert u.choose_flux_method(make_planet(pl_name="Override b"), overrides) == u.FLUX_OVERRIDE_RADIUS_TEFF
    assert u.choose_flux_method(make_planet(pl_name="Other b"), overrides) == u.FLUX_OVERRIDE_LOG_LUM
    assert u.choose_flux_method(make_planet(), overrides) == u.FLUX_INSOLATION
    assert u.choose_flux_method(make_planet(pl_insol_reflink=calculated), overrides) == u.FLUX_LUMINOSITY_AXIS
    assert u.choose_flux_method(make_planet(pl_insolerr1=np.nan), overrides) == u.FLUX_LUMINOSITY_AXIS
    assert u.choose_flux_method(make_planet(pl_insolerr1=np.nan, pl_orbsmax=np.nan), overrides) == \
        u.FLUX_INSOLATION_DEFAULT
