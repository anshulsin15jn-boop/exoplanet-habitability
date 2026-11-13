"""Monte Carlo propagation of the archive's error bars through the rocky and habitable zone rules.

For each planet we draw many possible "true" values of its radius (or mass), its star's
temperature, and the flux it receives, using the reported error bars. Each draw is then judged
with the same rules as the point estimate pipeline (Phase 2 rocky cutoffs, Phase 3 candidate
rule), and the share of draws that pass is the probability that the planet qualifies.

Error bars: the archive gives a value with an upper error (err1, positive) and a lower error
(err2, negative). We use a split normal draw: a standard normal number z is scaled by the upper
error when z > 0 and by the lower error when z < 0. Each side is drawn half the time, so the
reported value stays the median (archive values are usually posterior medians with 16th and
84th percentile errors).
"""

import zlib

import numpy as np

from src import habitable_zone as hz
from src import physics
from src import rocky

# Flux methods (how the draws of the flux are made for one planet)
FLUX_INSOLATION = "insolation error bars"          # archive pl_insol with its own errors
FLUX_LUMINOSITY_AXIS = "luminosity and orbit"      # S scaled by L / a^2 from drawn L and a
FLUX_OVERRIDE_RADIUS_TEFF = "override, L from R and Teff"  # corrected flux, L = R^2 (Teff/5772)^4
FLUX_OVERRIDE_LOG_LUM = "override, L from st_lum"  # corrected flux, L = 10**st_lum
FLUX_INSOLATION_DEFAULT = "insolation, default error"  # no way to propagate: default relative error

QUANTITIES = ["radius", "mass", "teff", "insolation", "axis", "star_radius", "log_lum"]


def symmetric_sigma(err_plus, err_minus):
    """Average of the two error bar sizes (err_minus may be given negative, as in the archive)."""
    return (np.abs(err_plus) + np.abs(err_minus)) / 2


def errors_or_default(value, err_plus, err_minus, default_fraction=None, default_absolute=None):
    """Return (upper sigma, lower sigma, used_default) for one value.

    Uses the reported errors when both exist and are positive. Otherwise falls back to the
    default: a fraction of the value (default_fraction) or a fixed size (default_absolute,
    used for quantities in log units such as st_lum). A missing value returns NaN sigmas.
    """
    if value is None or np.isnan(value):
        return np.nan, np.nan, False
    has_errors = (err_plus is not None and err_minus is not None
                  and not np.isnan(err_plus) and not np.isnan(err_minus)
                  and abs(err_plus) > 0 and abs(err_minus) > 0)
    if has_errors:
        return abs(err_plus), abs(err_minus), False
    if default_absolute is not None:
        return default_absolute, default_absolute, True
    return abs(value) * default_fraction, abs(value) * default_fraction, True


def split_normal(rng, center, sigma_plus, sigma_minus, size, positive=False, max_redraws=100):
    """Draw from a split normal with median ``center``.

    With positive=True, draws at or below zero are redrawn (a truncated distribution), because
    a radius, mass, flux or temperature can't be negative. Any still left after max_redraws
    rounds (only possible for absurd error bars) are set to a tiny positive number.
    """
    def draw(n):
        z = rng.standard_normal(n)
        return center + np.where(z > 0, z * sigma_plus, z * sigma_minus)

    values = draw(size)
    if positive:
        for _ in range(max_redraws):
            bad = values <= 0
            if not bad.any():
                break
            values[bad] = draw(int(bad.sum()))
        values = np.where(values <= 0, np.finfo(float).tiny, values)
    return values


def passes_rocky(values, rocky_path):
    """True for each draw that is rocky or possibly rocky (Phase 2 cutoffs).

    Radius path: radius <= 2.0 Earth radii. Mass path: mass <= 5.0 Earth masses.
    Excluded planets never pass.
    """
    values = np.asarray(values, dtype=float)
    if rocky_path == rocky.PATH_MEASURED_RADIUS:
        return values <= rocky.POSSIBLY_ROCKY_MAX_RADIUS
    if rocky_path == rocky.PATH_MASS_ONLY:
        return values <= rocky.ROCKY_MAX_MASS
    return np.zeros(values.shape, dtype=bool)


def passes_hz(flux, teff):
    """True for each draw inside the Kopparapu (2014) optimistic zone (the Phase 3 candidate rule).

    Stars inside 2600-7200 K use their own limits. Stars outside use the limits at the nearest
    valid temperature, which is exactly how the flagged TRAPPIST-1 candidates were admitted.
    """
    teff_used = hz.clamp_teff(np.asarray(teff, dtype=float), hz.KOPPARAPU_TEFF_RANGE)
    inner = hz.hz_flux_limit(teff_used, hz.KOPPARAPU_2014["recent_venus"])
    outer = hz.hz_flux_limit(teff_used, hz.KOPPARAPU_2014["early_mars"])
    flux = np.asarray(flux, dtype=float)
    return (flux <= inner) & (flux >= outer)


def planet_rng(seed, planet_name):
    """A random generator that depends only on the seed and the planet's name.

    So a planet gets the same draws whichever other planets are in the run.
    """
    return np.random.default_rng([seed, zlib.crc32(planet_name.encode("utf-8"))])


def simulate_planet(planet, n_draws, seed, defaults, isotropic_inclination=False):
    """Draw n_draws samples for one planet and judge each one.

    ``planet`` is a mapping with the keys listed in REQUIRED_KEYS. ``defaults`` maps each name in
    QUANTITIES to its default relative error (log_lum: default error in dex).
    isotropic_inclination=True is a sensitivity test only: a minimum mass (Msini) is turned into a
    true mass with a random orbit orientation (cos i uniform in 0 to 1), drawn from a separate
    generator so every other draw stays identical to the main run.
    Returns a dict with boolean arrays "rocky", "hz", "qualify" and the list of quantities
    that used a default error.
    """
    rng = planet_rng(seed, planet["pl_name"])
    defaulted = []

    def draw(quantity, value, err_plus, err_minus, positive=True):
        absolute = defaults[quantity] if quantity == "log_lum" else None
        fraction = None if quantity == "log_lum" else defaults[quantity]
        sigma_plus, sigma_minus, used_default = errors_or_default(value, err_plus, err_minus, fraction, absolute)
        if used_default:
            defaulted.append(quantity)
        return split_normal(rng, value, sigma_plus, sigma_minus, n_draws, positive=positive)

    # 1. Size: radius on the radius path, mass on the mass path
    path = planet["rocky_path"]
    if path == rocky.PATH_MEASURED_RADIUS:
        size = draw("radius", planet["pl_rade"], planet["pl_radeerr1"], planet["pl_radeerr2"])
    elif path == rocky.PATH_MASS_ONLY:
        size = draw("mass", planet["pl_bmasse"], planet["pl_bmasseerr1"], planet["pl_bmasseerr2"])
        if isotropic_inclination and planet.get("mass_type") == "minimum":
            cos_i = planet_rng(seed + 1, planet["pl_name"]).uniform(0.0, 1.0, n_draws)
            size = size / np.sqrt(1.0 - cos_i ** 2)
    else:
        size = np.full(n_draws, np.nan)
    is_rocky = passes_rocky(size, path)

    # 2. Star temperature (used for the HZ limits and, when needed, for the luminosity)
    teff0 = planet["st_teff"]
    teff = draw("teff", teff0, planet["st_tefferr1"], planet["st_tefferr2"])

    # 3. Flux
    method = planet["flux_method"]
    insol0 = planet["insol"]

    def luminosity_ratio(source):
        """L(draw) / L(central value) for the luminosity source used by this planet."""
        if source == "archive st_lum":
            log_lum = draw("log_lum", planet["st_lum"], planet["st_lumerr1"], planet["st_lumerr2"], positive=False)
            return 10.0 ** (log_lum - planet["st_lum"])
        star_radius = draw("star_radius", planet["st_rad"], planet["st_raderr1"], planet["st_raderr2"])
        return (physics.luminosity_from_radius_teff(star_radius, teff)
                / physics.luminosity_from_radius_teff(planet["st_rad"], teff0))

    if method == FLUX_INSOLATION:
        flux = draw("insolation", insol0, planet["pl_insolerr1"], planet["pl_insolerr2"])
    elif method == FLUX_LUMINOSITY_AXIS:
        axis = draw("axis", planet["pl_orbsmax"], planet["pl_orbsmaxerr1"], planet["pl_orbsmaxerr2"])
        flux = insol0 * luminosity_ratio(planet["luminosity_source"]) * (planet["pl_orbsmax"] / axis) ** 2
    elif method == FLUX_OVERRIDE_RADIUS_TEFF:
        flux = insol0 * luminosity_ratio("from R and Teff")
    elif method == FLUX_OVERRIDE_LOG_LUM:
        flux = insol0 * luminosity_ratio("archive st_lum")
    elif method == FLUX_INSOLATION_DEFAULT:
        flux = draw("insolation", insol0, np.nan, np.nan)
    else:
        raise ValueError(f"unknown flux method: {method}")

    # Orbit-averaged flux, exactly as the point estimate (eccentricity itself is not drawn)
    flux = flux * planet["eccentricity_factor"]
    in_hz = passes_hz(flux, teff)

    return {"rocky": is_rocky, "hz": in_hz, "qualify": is_rocky & in_hz, "defaulted": defaulted}


REQUIRED_KEYS = [
    "pl_name", "rocky_path", "pl_rade", "pl_radeerr1", "pl_radeerr2", "pl_bmasse", "pl_bmasseerr1",
    "pl_bmasseerr2", "st_teff", "st_tefferr1", "st_tefferr2", "insol", "pl_insolerr1", "pl_insolerr2",
    "pl_orbsmax", "pl_orbsmaxerr1", "pl_orbsmaxerr2", "st_lum", "st_lumerr1", "st_lumerr2", "st_rad",
    "st_raderr1", "st_raderr2", "luminosity_source", "flux_method", "eccentricity_factor",
]


def choose_flux_method(planet, override_sources):
    """Pick how one planet's flux is drawn.

    override_sources maps an overridden planet's name to its luminosity source
    ("from R and Teff" or "archive st_lum"), matching how flux_overrides.csv was derived.
    1. overridden planets: scale the corrected flux by the drawn luminosity
    2. an archive insolation that was measured (not "Calculated Value") with both error bars
    3. otherwise S = L / a^2, drawing L and a (the archive computes pl_insol this way too)
    4. if a is missing, the insolation with a default relative error
    """
    name = planet["pl_name"]
    if name in override_sources:
        return FLUX_OVERRIDE_RADIUS_TEFF if override_sources[name] == "from R and Teff" else FLUX_OVERRIDE_LOG_LUM
    reflink = planet.get("pl_insol_reflink")
    measured = isinstance(reflink, str) and "Calculated Value" not in reflink
    has_errors = not (np.isnan(planet["pl_insolerr1"]) or np.isnan(planet["pl_insolerr2"]))
    if measured and has_errors and not np.isnan(planet["pl_insol"]):
        return FLUX_INSOLATION
    has_luminosity = planet["luminosity_source"] in ("archive st_lum", "from R and Teff")
    if has_luminosity and not np.isnan(planet["pl_orbsmax"]):
        return FLUX_LUMINOSITY_AXIS
    return FLUX_INSOLATION_DEFAULT


def default_fractions(values, err_plus, err_minus, quantile=0.9):
    """The given quantile of the relative error (average of the two sides) among values that have both errors."""
    values, err_plus, err_minus = (np.asarray(x, dtype=float) for x in (values, err_plus, err_minus))
    ok = ~np.isnan(values) & ~np.isnan(err_plus) & ~np.isnan(err_minus) & (values > 0)
    return float(np.quantile(symmetric_sigma(err_plus[ok], err_minus[ok]) / values[ok], quantile))


def run_monte_carlo(planets, n_draws, seed, defaults, isotropic_inclination=False):
    """Probabilities for every row of a DataFrame (one planet per row).

    Returns a list of dicts with pl_name, p_rocky, p_hz, p_qualify and defaulted_errors.
    """
    results = []
    for planet in planets.to_dict("records"):
        draws = simulate_planet(planet, n_draws, seed, defaults, isotropic_inclination)
        results.append({
            "pl_name": planet["pl_name"],
            "p_rocky": float(draws["rocky"].mean()),
            "p_hz": float(draws["hz"].mean()),
            "p_qualify": float(draws["qualify"].mean()),
            "defaulted_errors": ", ".join(sorted(set(draws["defaulted"]))),
        })
    return results
