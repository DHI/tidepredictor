import numpy as np
import pandas as pd
from datetime import datetime, timedelta

from dataclasses import asdict
from tidepredictor.data import ConstituentRepository

import polars as pl

from .coef import Coef

import warnings

with warnings.catch_warnings():
    warnings.filterwarnings("ignore", category=RuntimeWarning)
    warnings.filterwarnings("ignore", category=UserWarning)
    from utide import reconstruct
from ..data import utide_constants
from .engine import predict_pyfes, resolve_engine


class LevelPredictor:
    """Predict tidal levels timeseries (surface elevation)

    Parameters
    ----------
    constituent_repo : ConstituentRepository
        Repository
    engine : {"pyfes", "utide"}, optional
        Prediction engine. Default: the repository's default, which is pyfes
        for FES2014 and utide for DTU14 (and for repositories without one).
    """

    def __init__(
        self, constituent_repo: ConstituentRepository, engine: str | None = None
    ) -> None:
        self._constituent_repo = constituent_repo
        self._engine = resolve_engine(engine, constituent_repo)

    def predict(
        self,
        lon: float,
        lat: float,
        start: datetime,
        end: datetime,
        interval: timedelta = timedelta(hours=1),
    ) -> pl.DataFrame:
        """Predict tide levels.

        Parameters
        ----------
        lon : float
            The longitude.
        lat : float
            The latitude.
        start : datetime
            The start date.
        end : datetime
            The end date.
        interval : timedelta
            The interval between predictions.

        Returns
        -------
        pl.DataFrame
            The predicted tide levels or currents.

        Notes
        -----
        With the pyfes engine, the prediction is made by
        [pyfes](https://github.com/CNES/aviso-fes), the FES producer's software:
        FES nodal corrections and astronomical arguments, inference of minor
        constituents and the long-period equilibrium tide.
        With the utide engine, it is made by the `reconstruct` function from
        [`UTide`](https://github.com/wesleybowman/UTide); constituents that utide
        does not know (e.g. Mtm) are skipped.
        """

        df = pl.DataFrame().with_columns(
            # TODO use ms instead of ns
            pl.datetime_range(start, end, interval=interval, time_unit="ns").alias(
                "time"
            ),
        )
        if self._engine == "pyfes":
            cons = self._constituent_repo.get_level_constituents(lon=lon, lat=lat)
            level = predict_pyfes(
                {name: (c.amplitude, c.phase) for name, c in cons.items()},
                df["time"].to_numpy(),
                lat,
                long_period_equilibrium=True,
            )
        else:
            # TODO do we need this?
            t = pd.date_range(start=start, end=end, freq=interval)
            coef = self._coef(
                lon=lon,
                lat=lat,
            )
            level = reconstruct(t, asdict(coef), verbose=False)["h"]

        return df.with_columns(pl.Series("level", level))

    def _coef(self, lon: float, lat: float) -> Coef:
        coef = Coef.template()

        cons = self._constituent_repo.get_level_constituents(lon=lon, lat=lat)

        ut_constants = utide_constants(cons)
        unames = ut_constants["const"]["name"]
        ufreqs = ut_constants["const"]["freq"]

        freq_map = {n.upper(): float(f) for n, f in zip(unames, ufreqs)}

        # skip constituents utide does not know (e.g. Mtm in FES atlases)
        cons = {k: v for k, v in cons.items() if k.upper() in freq_map}
        coef.A = np.array([v.amplitude for v in cons.values()])
        coef.g = np.array([v.phase for v in cons.values()])
        names = list(cons.keys())

        coef.name = names
        freqs = np.array([freq_map[name.upper()] for name in names])

        coef.aux["frq"] = freqs
        coef.aux["lind"] = np.array([unames.tolist().index(n) for n in names])
        coef.aux["lat"] = float(lat)

        return coef
