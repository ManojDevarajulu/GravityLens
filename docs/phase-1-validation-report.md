# GravLens-MMA: Phase 1 Data Quality & Warehouse Validation Report

**Execution Environment:** `gravitylens` InstaBox (`4 vCPU / 8 GiB RAM`), PostgreSQL 16 + `pg_sphere`  
**Catalog Source:** GLADE+ (`VII/291/gladep` via Harvard VizieR, filtered to `object_type = 'G'`, `d_L <= 1000 Mpc`)

---

## 1. Spatial Warehouse Integrity

| Check | Measured Result | Status |
| :--- | :--- | :--- |
| **`pg_sphere` Extension** | Enabled (`pg_sphere`) | Pass |
| **Total Ingested Galaxies** | `11,249,322` | Pass |
| **NULL Spherical Coords (`spoint`)** | `0` | Pass |
| **NULL `completeness_fraction`** | `0` | Pass |
| **B-Band Luminosity Missing** | `42,854` (`0.38%`) | Pass |
| **Local Group Imputed (`z < 0`)** | `6,234` | Pass |
| **Galactic Plane Extinction (`|b| < 10°`)** | `80,862` | Pass |
| **Database Indices** | `galaxy_pkey`, `idx_galaxy_nside512`, `idx_galaxy_nside64`, `idx_galaxy_coords_gist`, `idx_galaxy_distance` | Pass |

---

## 2. Sub-Second Spatial Crossmatch Latency Benchmark

Phase 1 requires spatial crossmatch queries to complete in `< 1.0s`:

- **HEALPix `NSIDE=512` Index Query** (500 pixels, `50–250 Mpc`, 90 rows returned): **`0.1233 s`** (`< 1.0s` Pass)
- **`pg_sphere` Spherical Cone Query** (`2.0°` radius around `RA=197.45, Dec=-23.38`, `20–80 Mpc`, 45 rows returned): **`0.0223 s`** (`< 1.0s` Pass)

---

## 3. Anisotropic Completeness Mask Summary (`NSIDE = 64`, `NSIDE = 16` Pooled `< 100 Mpc`)

- **Primary Schechter Calibration:** `Gehrels2016` ($\phi_* = 1.6 \times 10^{-2} h^3\text{ Mpc}^{-3}$, $M_B^* - 5\log_{10} h = -19.70$, $\alpha = -1.07$)
- **Secondary Schechter Calibration:** `Norberg2002` ($\phi_* = 1.61 \times 10^{-2} h^3\text{ Mpc}^{-3}$, $M_B^* - 5\log_{10} h = -19.66$, $\alpha = -1.21$)
- **Surface Grid:** `49,152` pixels $\times$ `10` shells (`50 Mpc` steps, `0–500 Mpc`) = `491,520` cells (`NSIDE=16` coarse pooling inside `100 Mpc` to suppress Poisson shot noise)
- **Overall Mean `completeness_fraction` across `galaxy`:** `0.5948`

| Distance Shell (Mpc) | Galaxies | Mean Completeness | High-Lat Mean (`|b| >= 10°`) | Galactic Plane Mean (`|b| < 10°`) | Mean Uncertainty |
| :--- | ---: | ---: | ---: | ---: | ---: |
| `0 – 50` | 36,202 | 0.4488 | 0.4570 | 0.4098 | 0.0138 |
| `50 – 100` | 71,818 | 0.5572 | 0.5898 | 0.4021 | 0.0233 |
| `100 – 150` | 131,479 | 0.3715 | 0.4075 | 0.2003 | 0.0146 |
| `150 – 200` | 208,465 | 0.4346 | 0.4848 | 0.1957 | 0.0201 |
| `200 – 250` | 297,692 | 0.4762 | 0.5368 | 0.1881 | 0.0239 |
| `250 – 300` | 397,545 | 0.5100 | 0.5832 | 0.1617 | 0.0267 |
| `300 – 350` | 490,120 | 0.5159 | 0.5988 | 0.1219 | 0.0287 |
| `350 – 400` | 573,744 | 0.4910 | 0.5766 | 0.0842 | 0.0299 |
| `400 – 450` | 634,523 | 0.4468 | 0.5290 | 0.0559 | 0.0298 |
| `450 – 500` | 695,842 | 0.4055 | 0.4829 | 0.0375 | 0.0292 |

*(Note: `17.38%` of NSIDE 64 pixels carry `high_completeness_uncertainty_flag = 1`, driven by the $|b| < 10^\circ$ Zone of Avoidance.)*

---

## 4. Generated Artifacts

- `data/processed/completeness_mask_nside64.fits` (`3.8 MB` on `gravitylens`, multi-extension HEALPix FITS)
- [completeness_sky_heatmap.png](file:///e:/new%20downloads/Projects/intern%20react/Portfolio%20projects/Astronomy/Gravity%20Lens/data/processed/completeness_sky_heatmap.png)
- [completeness_summary.json](file:///e:/new%20downloads/Projects/intern%20react/Portfolio%20projects/Astronomy/Gravity%20Lens/data/processed/completeness_summary.json)
- [warehouse_validation.json](file:///e:/new%20downloads/Projects/intern%20react/Portfolio%20projects/Astronomy/Gravity%20Lens/data/processed/warehouse_validation.json)
