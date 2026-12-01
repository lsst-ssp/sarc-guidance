"""Orbit fits and predictions with layup (https://github.com/Smithsonian/layup), which uses ASSIST.

One linkage at a time, in this process: layup's own parallel entry points start a fresh process pool per call (~7 s)
and do not carry the IAS15 setting below into it. The checker parallelises over linkages instead (check.py).
"""

from dataclasses import dataclass

import numpy as np
import spiceypy as spice
from _layup_cpp._core import set_ias15_min_dt
from layup.convert import convert
from layup.orbitfit import _orbitfit
from layup.routines import Observation, get_ephem, residuals_at_state
from layup.utilities.data_processing_utilities import LayupObservatory, parse_fit_result
from numpy.lib import recfunctions as rfn

FIT_COLUMNS = ("trkSub", "obsTime", "ra", "dec", "rmsRA", "rmsDec", "stn")


@dataclass
class Orbit:
    fit: np.ndarray  # layup's fit result (one row), the input to predictions
    chi2dof: float
    a: float  # au
    e: float
    sig_a: float  # 1-sigma uncertainties: au, -, degrees, au
    sig_e: float
    sig_i: float
    sig_q: float
    r: float  # heliocentric distance at the fit epoch, au


class Layup:
    def __init__(self, cache_dir):
        # A floor on IAS15 steps (days): without it some fits never finish (Smithsonian/layup#591).
        set_ias15_min_dt(1e-3)
        self.cache_dir = str(cache_dir)
        self.observatory = LayupObservatory(cache_dir=self.cache_dir)

    def _where(self, obs_time, stn):
        """Ephemeris time and barycentric observer position of each row."""
        et = np.array([spice.str2et(t) for t in obs_time])
        where = np.rec.fromarrays([np.asarray(stn, "<U10"), et], names=("stn", "et"))
        return et, self.observatory.obscodes_to_barycentric(where)

    def fit(self, rows, start=None):
        """Fit one linkage (FIT_COLUMNS; rmsRA/rmsDec are the weights, arcsec), from layup's own starting orbit or
        from start (an Orbit). None if the fit does not converge."""
        et, pos = self._where(rows.obsTime, rows.stn)
        data = rfn.merge_arrays([rfn.append_fields(rows, "et", et, usemask=False), pos], flatten=True, usemask=False)
        res = _orbitfit(
            data.view(np.recarray),
            self.cache_dir,
            "trkSub",
            weight_data="supplied",
            initial_guess=None if start is None else start.fit,
        )
        if res["flag"][0] != 0:
            return None
        k = convert(res, "KEP", cache_dir=self.cache_dir, primary_id_column_name="trkSub")[0]
        c = convert(res, "CART", cache_dir=self.cache_dir, primary_id_column_name="trkSub")[0]
        C = lambda p, q: k[f"cov_{p}_{q}"]  # in the order a, e, i, ...; angles in degrees
        a, e = k["a"], k["e"]
        var_q = (1 - e) ** 2 * C(0, 0) + a * a * C(1, 1) - 2 * a * (1 - e) * C(0, 1)
        sig = np.sqrt(np.maximum([C(0, 0), C(1, 1), C(2, 2), var_q], 0))
        return Orbit(
            res, res["csq"][0] / max(res["ndof"][0], 1), a, e, *sig, float(np.linalg.norm([c["x"], c["y"], c["z"]]))
        )

    def offsets(self, orbit, rows):
        """Each row's distance from the orbit's prediction, arcsec (layup's residuals at the fitted state).

        Not layup's predict(): for some near-Earth orbits it returns the antipode of the right direction.
        """
        et, pos = self._where(rows.obsTime, rows.stn)
        obs = [
            Observation.from_astrometry_with_id(
                str(r.trkSub),
                np.radians(r.ra),
                np.radians(r.dec),
                2451545.0 + t / 86400,
                [p["x"], p["y"], p["z"]],
                [p["vx"], p["vy"], p["vz"]],
            )
            for r, t, p in zip(rows, et, pos, strict=True)
        ]
        res = residuals_at_state(
            get_ephem(self.cache_dir), parse_fit_result(orbit.fit[0], orbit_colm_flag=False), obs, np.zeros((6, 6))
        )
        return np.degrees(np.hypot([r[0] for r in res], [r[1] for r in res])) * 3600
