"""
Data handling.
"""

from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Protocol

import xarray as xr

import warnings
import numpy as np

with warnings.catch_warnings():
    warnings.filterwarnings("ignore", category=RuntimeWarning)
    warnings.filterwarnings("ignore", category=UserWarning)
    import utide
    from utide.ellipse_params import ut_cs2cep


def _add_constituent(name: str, freq_rad_per_sec: float) -> dict:
    """
    Aux function to add a complete constituent to UTide with all required fields
    """

    const = utide.ut_constants

    new_const = const.copy()

    # Current number of constituents
    n_existing = len(new_const["const"]["name"])

    # Add to all arrays with appropriate default values
    new_const["const"]["name"] = np.append(new_const["const"]["name"], name)
    new_const["const"]["freq"] = np.append(new_const["const"]["freq"], freq_rad_per_sec)

    # Extend all other arrays to match
    for key, value in new_const["const"].items():
        if key not in ["name", "freq"] and isinstance(value, np.ndarray):
            if value.ndim == 1 and len(value) == n_existing:
                # 1D array - append appropriate default
                if "f" in key.lower() or key == "v0u":
                    default_val = 1.0  # nodal factors default to 1
                else:
                    default_val = 0.0  # most other things default to 0
                new_const["const"][key] = np.append(value, default_val)
            elif value.ndim == 2 and value.shape[0] == n_existing:
                # 2D array - append row of zeros
                zeros_row = np.zeros((1, value.shape[1]), dtype=value.dtype)
                new_const["const"][key] = np.vstack([value, zeros_row])
    return const


# MSqm is in the FES2014 atlas but not in utide's constituent table, which the
# utide engine needs it in

_MSQM_FREQ = 51.472 * 2 * np.pi / (365.25 * 24 * 3600)


def utide_constants(names: Iterable[str]) -> dict:
    """utide's constituent table, with MSQM added if `names` include it.

    Parameters
    ----------
    names : Iterable[str]
        The constituents about to be predicted with utide.

    Returns
    -------
    dict
        utide's (global) constituent table.
    """
    table = utide.ut_constants
    if "MSQM" in {n.upper() for n in names} and "MSQM" not in table["const"]["name"]:
        _add_constituent("MSQM", _MSQM_FREQ)
    return table


FES2014_CONSTITUENTS = [
    "2n2",
    "eps2",
    "j1",
    "k1",
    "k2",
    "l2",
    "la2",
    "m2",
    "m3",
    "m4",
    "m6",
    "m8",
    "mf",
    "mks2",
    "mm",
    "mn4",
    "ms4",
    "msf",
    "msqm",
    "mtm",  # Not in UTide: used by the pyfes engine, skipped by the utide engine
    "mu2",
    "n2",
    "n4",
    "nu2",
    "o1",
    "p1",
    "q1",
    "r2",
    "s1",
    "s2",
    "s4",
    "sa",
    "ssa",
    "t2",
]


@dataclass
class LevelConstituent:
    """
    Represents a tidal constituent.
    """

    name: str
    amplitude: float
    phase: float


@dataclass
class CurrentConstituent:
    """
    Represents a tidal constituent.
    """

    name: str
    phase: float
    major_axis: float
    minor_axis: float
    inclination: float


@dataclass
class UVConstituent:
    """
    Represents a tidal current constituent as separate eastward (u) and
    northward (v) amplitudes and phases, as stored in FES atlases.
    """

    name: str
    u_amplitude: float
    u_phase: float
    v_amplitude: float
    v_phase: float


class ConstituentReaderProtocol(Protocol):
    def get_level_constituents(
        self, *, lat: float, lon: float
    ) -> dict[str, LevelConstituent]: ...
    def get_current_constituents(
        self, *, lat: float, lon: float
    ) -> dict[str, CurrentConstituent]: ...


class ConstituentReaderDTU14:
    """
    Reads constituents from a DTU14 file.
    """

    def __init__(self, file_path: Path):
        self.file_path = file_path
        assert self.file_path.exists()

    def get_level_constituents(
        self, *, lat: float, lon: float
    ) -> dict[str, LevelConstituent]:
        """
        Reads constituents from a file and returns them as a dictionary.

        Parameters
        ----------
        lat : float
            The latitude.
        lon : float
            The longitude.

        Returns
        -------
        dict[str, Constituent]
            The constituents.
        """
        with xr.open_dataset(self.file_path) as ds:
            self._validate_data_domain(ds, lon, lat)

            df = ds.sel(lon=lon, lat=lat, method="nearest").to_dataframe()

            constituents = {}
            for name, amplitude, phase in zip(
                df["amplitude"].index, df["amplitude"], df["phase"]
            ):
                constituent = LevelConstituent(
                    name=name, amplitude=amplitude, phase=phase
                )
                constituents[name] = constituent

        return constituents

    def get_current_constituents(
        self, *, lat: float, lon: float
    ) -> dict[str, CurrentConstituent]:
        """Reads constituents from a file and returns them as a dictionary.

        Parameters
        ----------
        lat : float
            The latitude.
        lon : float
            The longitude.

        Returns
        -------
        dict[str, CurrentConstituent]
            The constituents.
        """
        with xr.open_dataset(self.file_path) as ds:
            self._validate_data_domain(ds, lon, lat)
            df = ds.sel(lon=lon, lat=lat, method="nearest").to_dataframe()

            constituents = {}
            for name, phase, major_axis, minor_axis, inclination in zip(
                df["phase"].index,
                df["phase"],
                df["major_axis"],
                df["minor_axis"],
                df["inclination"],
            ):
                constituent = CurrentConstituent(
                    name=name,
                    phase=phase,
                    major_axis=major_axis,
                    minor_axis=minor_axis,
                    inclination=inclination,
                )
                constituents[name] = constituent

        return constituents

    @staticmethod
    def _validate_data_domain(ds: xr.Dataset, lon: float, lat: float) -> None:
        """
        Validates the data domain.
        """
        if lon < ds.lon.min() or lon > ds.lon.max():
            raise ValueError(f"Longitude {lon} is outside the data domain")
        if lat < ds.lat.min() or lat > ds.lat.max():
            raise ValueError(f"Latitude {lat} is outside the data domain")


class ConstituentReaderFES:
    """
    Reads constituents from FES files.
    """

    def __init__(self, file_path: Path):
        self.file_path = file_path
        assert self.file_path.exists()

    def get_level_constituents(
        self, *, lat: float, lon: float
    ) -> dict[str, LevelConstituent]:
        """
        Reads constituents from a file and returns them as a dictionary.

        Parameters
        ----------
        lat : float
            The latitude.
        lon : float
            The longitude.

        Returns
        -------
        dict[str, Constituent]
            The constituents.
        """
        constituents = {}
        lon, lat = _convert_FES2014_coords(lon, lat)
        for cons in FES2014_CONSTITUENTS:
            file_path = self.file_path / f"{cons}.nc"
            name = cons.upper()

            if name == "LA2":  # Special case for LA2
                name = "LDA2"

            with xr.open_dataset(file_path) as ds:
                self._validate_data_domain(ds, lon, lat)

                df = ds.sel(lon=lon, lat=lat, method="nearest").to_dataframe()

                for amplitude, phase in zip(df["amplitude"], df["phase"]):
                    amplitude /= 100  # Convert from cm to m
                    constituent = LevelConstituent(
                        name=name, amplitude=amplitude, phase=phase
                    )
                    constituents[name] = constituent

        return constituents

    def get_current_constituents(
        self, *, lat: float, lon: float
    ) -> dict[str, CurrentConstituent]:
        """Reads constituents from a file and returns them as a dictionary.

        Parameters
        ----------
        lat : float
            The latitude.
        lon : float
            The longitude.

        Returns
        -------
        dict[str, CurrentConstituent]
            The constituents.
        """
        constituents = {}
        for name, uv in self.get_uv_constituents(lat=lat, lon=lon).items():
            Ug_rad = np.deg2rad(uv.u_phase)
            Vg_rad = np.deg2rad(uv.v_phase)

            # Convert amplitude and phase into cosine and sine coefficients
            Xu = uv.u_amplitude * np.cos(Ug_rad)
            Yu = uv.u_amplitude * np.sin(Ug_rad)
            Xv = uv.v_amplitude * np.cos(Vg_rad)
            Yv = uv.v_amplitude * np.sin(Vg_rad)

            major_axis, minor_axis, inclination, phase = ut_cs2cep(Xu, Yu, Xv, Yv)

            constituents[name] = CurrentConstituent(
                name=name,
                phase=phase,
                major_axis=major_axis,
                minor_axis=minor_axis,
                inclination=inclination,
            )
        return constituents

    def get_uv_constituents(
        self, *, lat: float, lon: float
    ) -> dict[str, UVConstituent]:
        """Reads the eastward and northward current constituents at the nearest node.

        Parameters
        ----------
        lat : float
            The latitude.
        lon : float
            The longitude.

        Returns
        -------
        dict[str, UVConstituent]
            The constituents, amplitudes in m/s and phases in degrees.
        """
        constituents = {}
        lon, lat = _convert_FES2014_coords(lon, lat)
        for cons in FES2014_CONSTITUENTS:
            file_path_u = self.file_path / "eastward_velocity" / f"{cons}.nc"
            file_path_v = self.file_path / "northward_velocity" / f"{cons}.nc"

            name = cons.upper()

            if name == "LA2":  # Special case for LA2
                name = "LDA2"

            with xr.open_dataset(file_path_u) as ds_u:
                self._validate_data_domain(ds_u, lon, lat)

                df_u = ds_u.sel(lon=lon, lat=lat, method="nearest").to_dataframe()

                Ua = df_u["Ua"].unique()[0] / 100  # conversion from cm/s to m/s
                Ug = df_u["Ug"].unique()[0]
            with xr.open_dataset(file_path_v) as ds_v:
                self._validate_data_domain(ds_v, lon, lat)

                df_v = ds_v.sel(lon=lon, lat=lat, method="nearest").to_dataframe()
                Va = df_v["Va"].unique()[0] / 100  # conversion from cm/s to m/s
                Vg = df_v["Vg"].unique()[0]

            constituents[name] = UVConstituent(
                name=name,
                u_amplitude=float(Ua),
                u_phase=float(Ug),
                v_amplitude=float(Va),
                v_phase=float(Vg),
            )
        return constituents

    @staticmethod
    def _validate_data_domain(ds: xr.Dataset, lon: float, lat: float) -> None:
        """
        Validates the data domain.
        """
        if lon < ds.lon.min() or lon > ds.lon.max():
            raise ValueError(f"Longitude {lon} is outside the data domain")
        if lat < ds.lat.min() or lat > ds.lat.max():
            raise ValueError(f"Latitude {lat} is outside the data domain")


class ConstituentRepository(Protocol):
    """
    A repository of tidal constituents.
    """

    def get_level_constituents(
        self, lon: float, lat: float
    ) -> dict[str, LevelConstituent]: ...

    def get_current_constituents(
        self, lon: float, lat: float
    ) -> dict[str, CurrentConstituent]: ...

    def get_bathymetry(self, lon: float, lat: float) -> float: ...


class FES2014ConstituentRepository:
    """
    A repository of tidal constituents for FES2014 model.
    FES2014 stores constituents in a directory with multiple files.

    Predictions from this repository use pyfes, the FES producer's engine,
    by default (see `LevelPredictor` and `CurrentPredictor`).
    """

    default_engine = "pyfes"

    def __init__(self, data_dir: Path) -> None:
        """
        Parameters
        ----------
        data_dir : Path
            The path to the FES2014 data directory.
        """
        self._data_dir = data_dir
        self._reader = ConstituentReaderFES(data_dir)

    def get_bathymetry(self, lon: float, lat: float) -> float:
        bathy_path = self._data_dir / "Bathymetry.nc"
        with xr.open_dataset(bathy_path) as ds:
            bathy = -ds.elevation.sel(lon=lon, lat=lat, method="nearest").item()
        return bathy

    def get_level_constituents(
        self, lon: float, lat: float
    ) -> dict[str, LevelConstituent]:
        """
        Get the level constituents for a given longitude and latitude.

        Parameters
        ----------
        lon : float
            The longitude.
        lat : float
            The latitude.

        Returns
        -------
        dict[str, LevelConstituent]
            The level constituents.
        """
        return self._reader.get_level_constituents(lat=lat, lon=lon)

    def get_current_constituents(
        self, lon: float, lat: float
    ) -> dict[str, CurrentConstituent]:
        """
        Get the current constituents for a given longitude and latitude.

        Parameters
        ----------
        lon : float
            The longitude.
        lat : float
            The latitude.

        Returns
        -------
        dict[str, CurrentConstituent]
            The current constituents.
        """
        return self._reader.get_current_constituents(lat=lat, lon=lon)

    def get_current_uv_constituents(
        self, lon: float, lat: float
    ) -> dict[str, UVConstituent]:
        """
        Get the eastward and northward current constituents for a given location.

        Parameters
        ----------
        lon : float
            The longitude.
        lat : float
            The latitude.

        Returns
        -------
        dict[str, UVConstituent]
            The constituents, amplitudes in m/s and phases in degrees.
        """
        return self._reader.get_uv_constituents(lat=lat, lon=lon)


class DTU14ConstituentRepository:
    """
    A repository of tidal constituents for DTU14 model.
    DTU14 stores all constituents in a single file.
    """

    default_engine = "utide"

    def __init__(self, data_file: Path) -> None:
        """
        Parameters
        ----------
        data_file : Path
            The path to the DTU14 data file.
        """
        self._data_file = data_file
        self._reader = ConstituentReaderDTU14(data_file)

    def get_bathymetry(self, lon: float, lat: float) -> float:
        with xr.open_dataset(self._data_file) as ds:
            bathy = -ds.bathymetry.sel(lon=lon, lat=lat, method="nearest").item()
        return bathy

    def get_level_constituents(
        self, lon: float, lat: float
    ) -> dict[str, LevelConstituent]:
        """
        Get the level constituents for a given longitude and latitude.

        Parameters
        ----------
        lon : float
            The longitude.
        lat : float
            The latitude.

        Returns
        -------
        dict[str, LevelConstituent]
            The level constituents.
        """
        return self._reader.get_level_constituents(lat=lat, lon=lon)

    def get_current_constituents(
        self, lon: float, lat: float
    ) -> dict[str, CurrentConstituent]:
        """
        Get the current constituents for a given longitude and latitude.

        Parameters
        ----------
        lon : float
            The longitude.
        lat : float
            The latitude.

        Returns
        -------
        dict[str, CurrentConstituent]
            The current constituents.
        """
        return self._reader.get_current_constituents(lat=lat, lon=lon)


def NetCDFConstituentRepository(
    fp: Path, *, model_name: str
) -> FES2014ConstituentRepository | DTU14ConstituentRepository:
    """
    Factory function to create the appropriate constituent repository.

    Parameters
    ----------
    fp : Path
        The path to the data (directory for FES2014, file for DTU14).
    model_name : str
        The model name, either "FES2014" or "DTU14".

    Returns
    -------
    FES2014ConstituentRepository | DTU14ConstituentRepository
        The appropriate repository instance.

    Raises
    ------
    ValueError
        If the model name is not supported.
    """
    model_name_upper = model_name.upper()

    if model_name_upper == "FES2014":
        return FES2014ConstituentRepository(fp)
    elif model_name_upper == "DTU14":
        return DTU14ConstituentRepository(fp)
    else:
        raise ValueError(
            f"Unsupported model name: {model_name}. Available models: 'DTU14' and 'FES2014'"
        )


def _convert_FES2014_coords(lon: float, lat: float) -> tuple[float, float]:
    """
    Function to convert coordinates to FES2014 format.

    Parameters
    ----------
    lat : float
        latitude in degrees (-90 to 90)
    lon : float
        longitude in degrees (-180 to 180)

    Returns
    -------
    tuple[float, float]
        Latitude and Longitude in corrected format for FES2014
    """

    # Conversion to FES2014 format
    return (lon + 360 if lon < 0 else lon, lat)
