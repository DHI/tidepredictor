"""Prediction engines: pyfes for FES atlases, utide otherwise.

FES atlases define their phase lags against the astronomical arguments and
nodal corrections of pyfes, the FES producer's own software (AVISO/CNES), so
pyfes is the reference engine for any prediction from FES constituents. On top
of the constituents it is given, pyfes infers minor constituents (spline
interpolation of admittances) and, for water levels, adds the long-period
equilibrium tide of the waves that are not in the atlas.
"""

from collections.abc import Mapping
from typing import Literal

import numpy as np
import pyfes

Engine = Literal["pyfes", "utide"]
ENGINES: tuple[str, ...] = ("pyfes", "utide")

# tidepredictor (utide) names that pyfes spells differently
_PYFES_NAMES = {"LDA2": "Lambda2"}


def resolve_engine(engine: str | None, constituent_repo: object) -> str:
    """Return the engine to use: the one asked for, else the repository's default.

    Repositories that do not state a default (e.g. user-defined ones) use utide.
    """
    if engine is None:
        engine = getattr(constituent_repo, "default_engine", "utide")
    if engine not in ENGINES:
        raise ValueError(f"Unknown engine: {engine!r}. Available engines: {ENGINES}")
    return engine


def predict_pyfes(
    constituents: Mapping[str, tuple[float, float]],
    time: np.ndarray,
    lat: float,
    *,
    long_period_equilibrium: bool,
) -> np.ndarray:
    """Predict a scalar tidal signal with pyfes from harmonic constituents.

    Parameters
    ----------
    constituents : Mapping[str, tuple[float, float]]
        Amplitude (m, or m/s for a current component) and phase lag (degrees)
        per constituent, keyed by tidepredictor's constituent names.
    time : np.ndarray
        Prediction times (UTC), as datetime64.
    lat : float
        Latitude in degrees, used by the long-period equilibrium tide.
    long_period_equilibrium : bool
        Add the long-period equilibrium tide of the waves missing from the
        constituents. Use it for water levels only.

    Returns
    -------
    np.ndarray
        The prediction, in m (or m/s).
    """
    # pyfes computes the long-period equilibrium tide in cm, so the
    # constituents are passed in cm and the result is converted back.
    cons_cm = {
        _PYFES_NAMES.get(name, name): (100.0 * amplitude, phase)
        for name, (amplitude, phase) in constituents.items()
    }
    settings = pyfes.FESSettings().with_compute_long_period_equilibrium(
        long_period_equilibrium
    )
    dates = np.asarray(time).astype("datetime64[us]")
    tide, long_period = pyfes.evaluate_tide_from_constituents(
        cons_cm, dates, float(lat), settings=settings
    )
    return (np.asarray(tide) + np.asarray(long_period)) / 100.0
