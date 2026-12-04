"""Positions of known objects seen from X05: MPC elements to states, ASSIST integration, light time.

Adapted from mjuric/ssp-tools (ssp/ephem_assist.py, ssp/util.py) at commit 83350d9, which matches Horizons'
astrometric positions to under a milliarcsecond. Simplified for a 5" match: no non-gravitational forces, ASSIST's own
perturbers (Pluto, the 16 sb441-n16 asteroids) are left out (perturbers()), and the observer comes from SPICE's
Earth orientation kernels rather than astropy and IERS-A. Uses ASSIST, REBOUND and spiceypy only: no layup or sorcha.
"""

from pathlib import Path

import numpy as np
import spiceypy as spice

GM_SUN = 0.01720209895**2  # au^3/d^2, the MPC's two-body GM
C = 173.144632674240  # au/d
AU_KM = 149597870.7
EARTH_RADIUS_KM = 6378.137  # the unit of the MPC's parallax constants
OBLIQUITY = np.radians(84381.448 / 3600)  # the J2000 ecliptic of MPC elements (as Horizons)
ECL_TO_EQ = np.array([[1, 0, 0], [0, np.cos(OBLIQUITY), -np.sin(OBLIQUITY)], [0, np.sin(OBLIQUITY), np.cos(OBLIQUITY)]])
# IAS15 settings tuned by ssp-tools against epsilon 1e-15: under 1 mas, also in deep NEO encounters. ASSIST resets
# them when attached, so they are set after.
ADAPTIVE_MODE, EPSILON = 2, 1e-11
PERTURBERS = range(10, 27)  # ASSIST's Pluto and sb441-n16 asteroids
# An orbit this close to a perturber's state is that perturber. MPCORB's rounded elements put Pluto 18,000 km from
# DE440's, the others 100-180 km, all within 0.02 m/s; no other orbit comes within 800,000 km and 5 km/s (ssp-tools).
SELF_AU, SELF_AU_DAY = 1e-3, 1e-3 * 86400 / AU_KM

# layup's downloads (cache_dir), in its order: later Earth orientation kernels take precedence.
KERNELS = (
    "naif0012.tls",
    "pck00010.pck",
    "earth_620120_260806.bpc",
    "earth_2026_260806_2126_predict.bpc",
    "earth_latest_high_prec.bpc",
)
PLANETS, ASTEROIDS, OBSCODES = "linux_p1550p2650.440", "sb441-n16.bsp", "ObsCodes.json"


class Sky:
    """One process's ephemeris: ASSIST's, SPICE's kernels and X05's place on Earth."""

    def __init__(self, cache_dir):
        import json

        import assist

        cache = self.cache_dir = Path(cache_dir)
        self.ephem = assist.Ephem(planets_path=str(cache / PLANETS), asteroids_path=str(cache / ASTEROIDS))
        for k in KERNELS:
            spice.furnsh(str(cache / k))
        code = json.loads((cache / OBSCODES).read_text())["X05"]
        lon = np.radians(code["Longitude"])
        self.site = (
            EARTH_RADIUS_KM / AU_KM * np.array([code["cos"] * np.cos(lon), code["cos"] * np.sin(lon), code["sin"]])
        )

    def body(self, name, t):
        """Barycentric (x, v) of an ASSIST body ("sun", "earth", or an index) at ASSIST time t."""
        p = self.ephem.get_particle(name, float(t))
        return np.array([p.x, p.y, p.z]), np.array([p.vx, p.vy, p.vz])

    def observer(self, t):
        """X05's barycentric position (au) at each ASSIST time t (TDB days from J2000)."""
        return np.array(
            [
                self.body("earth", x)[0] + spice.pxform("ITRF93", "J2000", x * 86400) @ self.site
                for x in np.atleast_1d(t)
            ]
        )

    def perturbers(self, x, v, t):
        """Which of the states (x, v at ASSIST time t) are ASSIST's own perturbers."""
        mine = np.zeros(len(x), bool)
        for b in PERTURBERS:
            bx = self.body(b, t)[0]
            bv = (self.body(b, t + 0.01)[0] - self.body(b, t - 0.01)[0]) / 0.02  # ASSIST gives asteroids no velocity
            mine |= (np.linalg.norm(x - bx, axis=1) < SELF_AU) & (np.linalg.norm(v - bv, axis=1) < SELF_AU_DAY)
        return mine


def utc(jd):
    """ASSIST time (TDB days from J2000) of UTC Julian dates."""
    return np.array([spice.str2et(f"JD {x:.9f}") / 86400 for x in np.atleast_1d(jd)])


def tt(jd):
    """ASSIST time of TT Julian dates (MPC epochs)."""
    return np.array([spice.unitim(spice.unitim(x, "JDTDT", "TDT"), "TDT", "TDB") / 86400 for x in np.atleast_1d(jd)])


def anomaly(M, e):
    """Eccentric (e < 1) or hyperbolic (e > 1) anomaly for mean anomaly M (radians)."""
    E = np.empty_like(M)
    ell = e < 1
    E[ell] = newton(lambda E, e: E - e * np.sin(E), lambda E, e: 1 - e * np.cos(E), M[ell], e[ell], M[ell])
    hyp = ~ell
    start = np.arcsinh(M[hyp] / e[hyp])
    E[hyp] = newton(lambda H, e: e * np.sinh(H) - H, lambda H, e: e * np.cosh(H) - 1, M[hyp], e[hyp], start)
    return E


def newton(f, fp, M, e, E, tol=1e-13):
    """Solve f(E, e) = M by Newton's method from E, each step at most 1 radian, iterating only where not converged."""
    M, e, E = (np.array(a, float) for a in np.broadcast_arrays(M, e, E))
    left = np.arange(len(M))
    for _ in range(100):
        step = np.clip((f(E[left], e[left]) - M[left]) / fp(E[left], e[left]), -1, 1)
        E[left] -= step
        left = left[np.abs(step) > tol * np.maximum(1, np.abs(E[left]))]
        if not len(left):
            break
    return E


def kepler(q, e, R, dt):
    """Heliocentric (x, v) at dt days after perihelion of two-body orbits (q, e, rotation R from the perifocal frame,
    shape (n, 3, 3)); dt shape (n,)."""
    a = q / (1 - e)  # negative for hyperbolic orbits
    n = np.sqrt(GM_SUN / np.abs(a) ** 3)
    E = anomaly(n * dt, e)
    ell = e < 1
    c, s = np.where(ell, np.cos(E), np.cosh(E)), np.where(ell, np.sin(E), np.sinh(E))
    b = np.abs(a) * np.sqrt(np.abs(1 - e * e))
    Edot = n / np.where(ell, 1 - e * c, e * c - 1)
    pos = np.stack([np.where(ell, a * (c - e), -a * (e - c)), b * s, 0 * s], 1)
    vel = np.stack([np.where(ell, -a * s, a * s) * Edot, b * c * Edot, 0 * s], 1)
    return np.einsum("nij,nj->ni", R, pos), np.einsum("nij,nj->ni", R, vel)


def perifocal(i, node, peri):
    """Rotation perifocal -> frame of the angles (radians), shape (n, 3, 3)."""
    cO, sO, cw, sw, ci, si = np.cos(node), np.sin(node), np.cos(peri), np.sin(peri), np.cos(i), np.sin(i)
    return np.stack(
        [
            np.stack([cO * cw - sO * sw * ci, -cO * sw - sO * cw * ci, sO * si], -1),
            np.stack([sO * cw + cO * sw * ci, -sO * sw + cO * cw * ci, -cO * si], -1),
            np.stack([sw * si, cw * si, ci], -1),
        ],
        -2,
    )


def from_elements(q, e, i, node, peri, tp, epoch):
    """Heliocentric equatorial (x, v) at epoch of MPC cometary elements (ecliptic J2000, degrees, TT Julian dates)."""
    R = ECL_TO_EQ @ perifocal(*np.radians([i, node, peri]))
    return kepler(q, e, R, epoch - tp)


def to_elements(x, v):
    """Two-body (q, e, R, M0, n) of heliocentric states, for kepler(): dt = (t - t0) + M0 / n."""
    h = np.cross(x, v)
    r = np.linalg.norm(x, axis=1)
    ev = np.cross(v, h) / GM_SUN - x / r[:, None]
    e = np.linalg.norm(ev, axis=1)
    p = np.einsum("ni,ni->n", h, h) / GM_SUN
    q = p / (1 + e)
    P = ev / e[:, None]
    W = h / np.linalg.norm(h, axis=1)[:, None]
    R = np.stack([P, np.cross(W, P), W], -1)
    a = q / (1 - e)
    n = np.sqrt(GM_SUN / np.abs(a) ** 3)
    nu = np.arctan2(np.einsum("ni,ni->n", np.cross(P, x), W), np.einsum("ni,ni->n", P, x))
    ell = e < 1
    with np.errstate(invalid="ignore"):
        E = np.where(
            ell,
            2 * np.arctan(np.sqrt(np.abs((1 - e) / (1 + e))) * np.tan(nu / 2)),
            2 * np.arctanh(np.sqrt(np.abs((e - 1) / (e + 1))) * np.tan(nu / 2)),
        )
    M = np.where(ell, E - e * np.sin(E), e * np.sinh(E) - E)
    return q, e, R, M, n


def integrate(sky, x, v, t0, times, max_steps=None):
    """(X, V, steps): barycentric positions and velocities, shape (len(times), n, 3), of test particles with
    barycentric x, v (n, 3) at ASSIST time t0, at each of times (ASSIST times, any order), and the IAS15 steps taken.
    X and V are None if the integration was stopped after max_steps steps."""
    import assist
    import rebound

    sim = rebound.Simulation()
    sim.t = float(t0)
    ax = assist.Extras(sim, sky.ephem)
    sim.ri_ias15.adaptive_mode, sim.ri_ias15.epsilon = ADAPTIVE_MODE, EPSILON
    for a, b in zip(x, v, strict=True):
        sim.add(x=a[0], y=a[1], z=a[2], vx=b[0], vy=b[1], vz=b[2])
    stopped = []
    if max_steps is not None:

        def heartbeat(simp):
            if simp.contents.steps_done > max_steps:
                stopped.append(True)
                simp.contents.stop()

        sim.heartbeat = heartbeat
    X, V = np.empty((len(times), len(x), 3)), np.empty((len(times), len(x), 3))
    for k in np.argsort(times):
        ax.integrate_or_interpolate(float(times[k]))
        if stopped:
            return None, None, sim.steps_done
        p = sim.particles  # integrate_or_interpolate swaps the particles: fetch them again every time
        X[k] = [(p[j].x, p[j].y, p[j].z) for j in range(len(x))]
        V[k] = [(p[j].vx, p[j].vy, p[j].vz) for j in range(len(x))]
    return X, V, sim.steps_done


def emitted(x, v, sun, obs):
    """Observer-to-object vectors, light-time corrected, of barycentric x, v at the observation time (ssp-tools'
    second-order expansion with the Sun's acceleration; sun, obs: barycentric, broadcast against x)."""
    h = x - sun
    acc = -GM_SUN * h / np.linalg.norm(h, axis=-1, keepdims=True) ** 3
    tau = 0
    for _ in range(3):
        rho = x - tau * v + tau * tau / 2 * acc - obs
        tau = np.linalg.norm(rho, axis=-1, keepdims=True) / C
    return x - tau * v + tau * tau / 2 * acc - obs


def radec(rho):
    """RA, Dec (degrees) of vectors (..., 3)."""
    return (
        np.degrees(np.arctan2(rho[..., 1], rho[..., 0])) % 360,
        np.degrees(np.arcsin(rho[..., 2] / np.linalg.norm(rho, axis=-1))),
    )
