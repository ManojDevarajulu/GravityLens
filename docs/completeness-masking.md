# GravLens-MMA: Anisotropic Completeness Masking Methodology

## Overview

GLADE+ is a composite catalog assembled from multiple heterogeneous galaxy surveys (HyperLEDA, GWGC, 2MASS, WISExSCOS, SDSS). Survey completeness varies strongly with sky position (extinction near the Galactic plane $|b| < 10^\circ$, survey footprint boundaries) and luminosity distance $d_L$. Modeling `completeness_fraction` explicitly prevents downstream rankers from conflating poor survey coverage with absence of host galaxies.

---

## Spatial & Distance Discretization

- **Sky Resolution:** HEALPix `NSIDE = 64`, `RING` ordering, ICRS J2000.0 (`49,152` pixels; solid angle $\Omega_{64} = 4\pi / 49152 \approx 2.556 \times 10^{-4}\text{ sr} \approx 0.839\text{ deg}^2$ per pixel).
- **Distance Shells:** Contiguous $\Delta d_L = 50\text{ Mpc}$ spherical shells (`0–50`, `50–100`, ..., `450–500 Mpc`, extendable to `1000 Mpc` for clamping).
- **Shell Pixel Volume:**
  $$V_{\text{shell, pix}} = \frac{\Omega_{64}}{3} \left(d_{\text{outer}}^3 - d_{\text{inner}}^3\right)$$

---

## Schechter B-Band Luminosity Function Calibrations

For each pixel $p$ and distance shell $s$:
$$\rho_{\text{obs}}(p, s) = \frac{\sum_{g \in (p, s)} L_{B,g}}{V_{\text{shell, pix}}}, \qquad C(p, s) = \operatorname{clip}\left(\frac{\rho_{\text{obs}}(p, s)}{\rho_{\text{exp}}}, 0.0, 1.0\right)$$

Expected B-band luminosity density is computed analytically from the Schechter luminosity function using $M_{\odot,B} = 5.36$ and Planck 2018 $h = 0.674$:
$$\rho_{\text{exp}} = \phi_* L_* \Gamma(\alpha + 2)$$

Two independent published calibrations are evaluated:
1. **Primary (`Gehrels2016` / Dálya et al. 2022):** $\phi_* = 1.6 \times 10^{-2} h^3\text{ Mpc}^{-3}$, $M_B^* - 5\log_{10} h = -19.70$, $\alpha = -1.07$.
2. **Secondary (`Norberg2002` / 2dFGRS):** $\phi_* = 1.61 \times 10^{-2} h^3\text{ Mpc}^{-3}$, $M_B^* - 5\log_{10} h = -19.66$, $\alpha = -1.21$.

---

## Uncertainty & Galactic Plane Handling

- **Calibration Uncertainty:** `completeness_uncertainty` $= |C_{\text{primary}}(p, s) - C_{\text{secondary}}(p, s)|$.
- **High-Uncertainty Flag:** `high_completeness_uncertainty_flag = 1` whenever `completeness_uncertainty > 0.20` **or** the pixel center lies within the Zone of Avoidance ($|b| < 10^\circ$).
- **Per-Galaxy Assignment:** Each galaxy receives values via linear interpolation across shell midpoints along its `healpix_nside64` pixel (clamped at boundary shell midpoints).

---

## Output Artifacts

Produced by `python -m src.ingestion.compute_completeness`:
1. `data/processed/completeness_mask_nside64.fits` — Multi-extension FITS (`COMPLETENESS`, `UNCERTAINTY`, `SHELLS`) in `RING` ordering.
2. `data/processed/completeness_sky_heatmap.png` — All-sky Mollweide projection at the $100\text{ Mpc}$ reference shell.
3. `data/processed/completeness_summary.json` — Per-shell completeness statistics stratified by high-latitude vs. Galactic plane regions.
4. `completeness_mask_surface` table + updated `galaxy` columns in PostgreSQL.
