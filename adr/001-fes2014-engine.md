# ADR-001: Predict FES2014 tides with pyfes

**Status:** Draft
**Date:** 2026-12

## Context

Up to 0.3.0, FES2014 tides were predicted with UTide. That is not the prediction the atlas was made for. UTide's astronomical arguments and nodal corrections differ from those of pyfes, the FES producer's software. UTide also skips Mtm and does not infer the minor constituents the atlas leaves out, and it adds no long-period equilibrium tide.

Two convention differences were raised in an external qualification of v0.2.1:

- **S1**: UTide follows Foreman's tables. Its S1 argument (Doodson 164.556, phase constant −0.75 cycle) is 166.8° from FES's. With nodal corrections on, UTide also applies satellite terms to S1, which FES does not: amplitude × 0.70, phase −153.8° in all. The resulting error is about 1.6 times the S1 amplitude, which in FES2014 is 0.3–2.1 cm at the gauges below (up to 3.5 cm error at Beihai).
- **Sa**: UTide includes the solar perigee in Sa's argument, so it leads pyfes by 76.8° (≈ 360° − p₁). FES2014's Sa is at most 0.06 cm at the sites we checked, so the effect is negligible.

**Performance.** Both engines' FES2014 water levels were compared with six tide gauges. Three are semidiurnal gauges in Norway, every 10 minutes over 2024-01 to 2025-06. Three are diurnal gauges, hourly research-quality data from UHSLC: Hon Dau (Gulf of Tonkin, Feb–Dec 1995, the only recent data), Beihai (Gulf of Tonkin, 1996-01 to 1997-06) and Dauphin Island (Gulf of Mexico, 2020-01 to 2021-06). The reference is the gauge's own tide: a harmonic analysis over the same period, without periods over 30 days. High-water timing is the median absolute difference from the gauge tide.

| Gauge | Regime | Engine | Bias (cm) | RMSE (cm) | Unbiased RMSE (cm) | Max error (cm) | Correlation | High-water timing (min) |
|---|---|---|---:|---:|---:|---:|---:|---:|
| Andenes | semidiurnal | UTide | 0.0 | 3.75 | 3.75 | 12.0 | 0.997 | 2.3 |
| | | pyfes | 0.9 | 3.68 | 3.56 | 11.9 | 0.998 | 2.2 |
| Stavanger | semidiurnal | UTide | 0.0 | 7.36 | 7.36 | 21.4 | 0.896 | 21.0 |
| | | pyfes | 0.7 | 7.32 | 7.29 | 20.0 | 0.900 | 20.8 |
| Tregde | semidiurnal | UTide | 0.0 | 2.56 | 2.56 | 8.7 | 0.950 | 18.6 |
| | | pyfes | 0.6 | 2.51 | 2.43 | 9.2 | 0.954 | 18.2 |
| Hon Dau | diurnal | UTide | −0.2 | 8.08 | 8.08 | 25.3 | 0.994 | 23.0 |
| | | pyfes | 0.4 | 8.64 | 8.63 | 26.9 | 0.993 | 25.5 |
| Beihai | diurnal | UTide | −0.3 | 12.10 | 12.09 | 38.4 | 0.993 | 11.2 |
| | | pyfes | 0.3 | 11.47 | 11.47 | 31.3 | 0.994 | 7.5 |
| Dauphin Island | diurnal | UTide | 0.0 | 7.80 | 7.80 | 25.9 | 0.862 | 58.3 |
| | | pyfes | 0.0 | 7.84 | 7.84 | 26.2 | 0.862 | 58.9 |

Against the observed water level, with its mean removed and surge included, the two engines are within 2 % of each other at every gauge (14–20 cm RMSE).

**Comparison.**
- Neither engine is better at every gauge. Against UTide, pyfes's unbiased RMSE is 5.0 %, 1.1 % and 5.1 % lower at the semidiurnal gauges. At the diurnal gauges it is 5.2 % lower at Beihai (high water 7.5 instead of 11.2 min off), 6.8 % higher at Hon Dau, and about the same (+0.5 %) at Dauphin Island.
- The engine matters less than the atlas. The differences between engines (at most 7 %) are small next to FES2014's own error at these gauges, 2.4–12 cm for the tide. They also depend on the reference: with a harmonic analysis over the whole Andenes record (1991–2025), UTide comes out closer instead.
- pyfes's bias of up to ±0.9 cm is the 18.6-year nodal tide, part of the long-period equilibrium tide that only pyfes adds. Over a year or two it acts as an offset, which a short harmonic analysis of the gauge absorbs into mean sea level; it averages out over 19 years.
- Without gauges, the engines differ most in diurnal regimes: up to 21 cm, with high water 13 minutes apart in the Gulf of Tonkin, and 3–10 cm elsewhere. Most of this comes from the minor constituents pyfes infers.

## Decision

Accuracy against tide gauges does not decide between the engines, so the choice rests on conformance with the atlas.

- **FES2014**: pyfes by default, for levels and currents. pyfes uses the conventions FES2014 is defined in, and against tide gauges it is as accurate as UTide, so conformance costs nothing in accuracy. Predictions match pyfes to rounding, so any FES user can reproduce them with the producer's own software. `engine="utide"` reproduces 0.3.0 exactly.
- **DTU14**: UTide by default.

## Alternatives Considered

- **Stay on UTide**: about as accurate at the gauges, but its predictions do not follow the atlas's conventions and miss the minor constituents the atlas relies on inferring.
- **pyfes as an option, UTide as the default**: avoids a second change after 0.3.0, but keeps UTide's known convention differences (S1, Sa, MSqm, Mtm) as the default, for no gain in accuracy. Users who need 0.3.0 results keep them with `engine="utide"`.
- **pyfes for DTU14 too**: our DTU14 is DTU-TPXO8, whose reference software is OTPS, not pyfes. Its currents are stored as ellipses, not u/v. It would need its own comparison.
- **Use pyfes directly**: tidepredictor adds one API and CLI for both atlases, current profiles over depth, and point lookup that rejects land points.

## Consequences

- From 0.3.0 to 0.4.0, FES2014 levels change by 1–4 cm RMS at semidiurnal sites and up to 21 cm and 13 min at diurnal sites. Currents change too; they are not quantified here. The 0.4.0 release notes state the size of the change and how to keep 0.3.0 results (`engine="utide"`).
- New dependency: pyfes `>=2026.5.2,<2026.10`. pyfes 2026.10.0 is published as source only, and building it needs a C++ toolchain and Boost, so it is excluded until it ships wheels. In 2026.5.2, predicting from constituents works only with spline inference, which is the one we use.
- Two engines to test and document.
