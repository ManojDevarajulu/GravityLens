# GravLens-MMA: Phase 2 Alert Parsing & 3D Crossmatch Latency Report

**Execution Environment:** `gravitylens` InstaBox (`4 vCPU / 8 GiB RAM`), PostgreSQL 16 (`11,249,322` GLADE+ galaxies)  
**SLA Requirement:** `< 60.0 s` end-to-end from alert receipt to candidate delivery

---

## 1. Real LVK Event Benchmarks (GraceDB Fixtures)

Both test events are large, poorly localized regions (`> 10,000 deg²`): more than 100,000 galaxies match the 99% region, so both fall back to 90% and are capped at 50,000 candidates.

| Metric | `S230529ay` (O4 NSBH) | `S190425z` (O3 BNS) |
| :--- | ---: | ---: |
| **Sky Map Format** | `NUNIQ` Multi-Order FITS | `NESTED` Flat FITS (`NSIDE=256`) |
| **90% / 95% Sky Area** | `24,222.0 deg²` / `29,022.8 deg²` | `10,182.6 deg²` / `12,549.0 deg²` |
| **Distance Mode ± Sigma** | `237.09 ± 61.78 Mpc` | `160.72 ± 42.09 Mpc` |
| **Query Pixels (`NSIDE=512`)** | `2,683,904` | `1,336,520` |
| **Credible Level Used** | `0.90` | `0.90` |
| **Galaxies Matched at That Level** | `879,122` | `208,907` |
| **Candidates Persisted (capped)** | `50,000` | `50,000` |
| **Share of 99%-Region Score Kept** | `37.9%` | `79.5%` |
| **Parse Sky Map** | `0.514 s` | `0.298 s` |
| **Stage 1 Server-Side Match** | `31.059 s` | `19.043 s` |
| **Stage 2 Distance Likelihood** | `0.006 s` | `0.004 s` |
| **Feature Assembly** | `0.064 s` | `0.070 s` |
| **PostgreSQL `COPY` Write** | `1.491 s` | `1.330 s` |
| **Total, Second Run** | **`33.164 s`** | **`20.748 s`** |
| **Total, First Run** | `52.749 s` | `22.670 s` |

Timings start at a local sky map file. They exclude alert delivery and sky map download.

**Known limitation.** The 50,000 cap discards most of the score for very large localizations. "Score" is the sum of volume probability density x B-band luminosity over matched galaxies in the 99% region; the kept set already holds the highest-scoring galaxies within the 90% region, so only a larger cap or region can retain more.

---

## 2. IR1 / O4 Compatibility & Realism Upgrades Implemented

1. **Unified Alert Ingestion (`src/alert/voevent_parser.py`):** Parses both **IGWN/LVK O4 & IR1 GCN Kafka JSON** (`igwn.gwalert` with Base64-encoded embedded sky maps) and **legacy O3 VOEvent XML**.
2. **Native `NUNIQ` MOC + Arbitrary Flat HEALPix (`src/alert/skymap_parser.py`):** Decodes `UNIQ` multi-order pixels directly via `astropy-healpix` (`BSD-3-Clause`, zero GPL embedding) and projects credible cells onto `NSIDE=512` `RING` indices.
3. **Volume Probability Density (Singer et al. 2016) with Galaxy Distance Error (`src/crossmatch/distance_filter.py`):** Evaluates $\text{DISTNORM}\,\mathcal{N}(d \mid \mu, \sigma_{\text{eff}})$ (Phase 0 Amendment A1) with $\sigma_{\text{eff}} = \sqrt{\sigma_{\text{GW}}^2 + \sigma_{d,\text{gal}}^2}$.
4. **Local Neighbor Density & Luminosity Dominance (`src/crossmatch/feature_assembler.py`):** Vectorized `scipy.spatial.cKDTree` 1 Mpc projected neighbor density + `NSIDE=64` tile luminosity dominance.
