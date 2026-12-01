"""The linkage rules of RULES.md, as functions of a linkage's rows. No orbit fitting here."""

import numpy as np

SUPPORT_SEP = 0.6  # arcsec: a supporting detection's distance from the prediction
SUPPORT_PAD = 10  # nights before the first / after the last tracklet night
APPARITION_GAP = 237  # nights: a longer gap starts a new apparition
TNO_DISTANCE = 30.0  # au


def night(mjd):
    """The night of each row: nights run from noon to noon UTC."""
    return np.floor(np.asarray(mjd) - 0.5).astype(int)


def sep(ra1, dec1, ra2, dec2):
    """Angular separation in arcsec (small angles), degrees in."""
    dra = (np.asarray(ra2) - ra1 + 180) % 360 - 180
    return 3600 * np.hypot(dra * np.cos(np.radians(dec1)), np.asarray(dec2) - dec1)


def on_tracklet_night(mjd, ra, dec, min_sep, min_duration):
    """Rows on tracklet nights: 2+ rows whose first and last (in time) are at least min_sep arcsec and
    min_duration minutes apart."""
    n = night(mjd)
    out = np.zeros(len(n), bool)
    for k in np.unique(n):
        i = np.flatnonzero(n == k)
        i = i[np.argsort(mjd[i])]
        out[i] = (
            len(i) >= 2
            and sep(ra[i[0]], dec[i[0]], ra[i[-1]], dec[i[-1]]) >= min_sep
            and (mjd[i[-1]] - mjd[i[0]]) * 1440 >= min_duration
        )
    return out


def is_tno(orbit):
    """Bound with a >= 30 au, or unbound and at least 30 au from the Sun at the fit epoch."""
    if orbit is None:
        return False
    return orbit.a >= TNO_DISTANCE if orbit.e < 1 else orbit.r >= TNO_DISTANCE


def counts(mjd):
    """The rules that need only the rows' times."""
    nights, per = np.unique(night(mjd), return_counts=True)
    n, arc = len(nights), mjd.max() - mjd.min()
    sizes = [len(a) for a in np.split(nights, np.flatnonzero(np.diff(nights) > APPARITION_GAP) + 1)]
    big = sorted(sizes, reverse=True) + [0]
    na = len(sizes)
    return {
        "nights": n >= 3,
        "arc": arc >= 3,
        "three-night-arc": not (n == 3 and arc > 15),
        "ends": not (per[0] == 1 and per[-1] == 1),
        "second-apparition": not (na == 2 and sizes[1] == 1),
        "apparitions": na == 1
        or (na == 2 and big[0] >= 3 and big[1] >= 2)
        or (na in (3, 4) and big[0] >= 3)
        or (na >= 5 and (big[0] >= 3 or big[1] >= 2)),
    }


def fit(mjd, orbit, rms):
    """The rules on the orbit fitted to the rows; rms is the per-coordinate residual rms in arcsec.

    orbit-quality is the MPC's rejection after an orbit fit: exactly 3 nights, an arc under 15 days, rms over 0.25"
    and an insufficient orbit, all together. The MPC defines orbit quality only for 3 nights, so with more nights
    (its other clause) the orbit counts as sufficient and only a fit that does not converge is rejected.
    """
    if orbit is None:
        return dict.fromkeys(("fit", "chi2", "orbit-quality"), False)
    n, arc = len(np.unique(night(mjd))), mjd.max() - mjd.min()
    sufficient = (
        orbit.sig_a < 0.05 and orbit.sig_q < 0.05 and orbit.sig_e < 0.05 and orbit.sig_i < 0.5 and orbit.e < 0.5
    )
    return {
        "fit": True,
        "chi2": orbit.chi2dof <= 2,
        "orbit-quality": not (n == 3 and arc < 15 and rms > 0.25 and not sufficient),
    }


def duplicate_time(mjd):
    """No two rows in the same second: almost always a deblender parent and its child (ssp-submit's internal-dup)."""
    seconds = np.round(np.asarray(mjd) * 86400)
    return len(np.unique(seconds)) == len(seconds)


def tno_window(mjd):
    """Some span whose first and last nights are fewer than 30 nights apart holds at least 8 rows on at least 6 nights."""
    nights, per = np.unique(night(mjd), return_counts=True)
    for i in range(len(nights)):
        k = np.searchsorted(nights, nights[i] + 30)  # the widest span starting at night i
        if k - i >= 6 and per[i:k].sum() >= 8:
            return True
    return False
