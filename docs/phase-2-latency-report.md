# GravLens-MMA: Phase 2 Alert Parsing & 3D Crossmatch Latency Report

**Execution Environment:** `gravitylens` InstaBox (`4 vCPU / 8 GiB RAM`), PostgreSQL 16 (`11,249,322` GLADE+ galaxies)  
**SLA Requirement:** `< 60.0 s` end-to-end from alert receipt to candidate delivery

---

## 1. Real LVK Event Benchmarks (GraceDB Fixtures)

Both test events are large poorly-localized gravitational-wave regions (`> 10,000 deg²`), exercising the worst-case spatial crossmatch path (`99% → 90%` credible-region fallback + server-side `TEMP TABLE` join + `50,000`-candidate budget cap):

| Metric | `S230529ay` (O4 NSBH) | `S190425z` (O3 BNS) |
| :--- | ---: | ---: |
| **Sky Map Format** | `NUNIQ` Multi-Order FITS (`multiorder.fits`) | `NESTED` Flat FITS (`NSIDE=256`) |
| **90% / 95% Sky Area** | `24,222.0 deg²` / `29,022.8 deg²` | `10,182.6 deg²` / `12,549.0 deg²` |
| **Distance Mode ± Sigma** | `237.09 ± 61.78 Mpc` | `160.72 ± 42.09 Mpc` |
| **Query Pixels (`NSIDE=512`)** | `2,683,904` | `1,336,520` |
| **Credible Level Used** | `0.90` (fallback triggered) | `0.90` (fallback triggered) |
| **Final Candidates Persisted** | `49,994` | `49,978` |
| **Parse Sky Map** | `0.602 s` | `0.302 s` |
| **Stage 1 Spatial + SQL Distance** | `31.634 s` | `18.829 s` |
| **Stage 2 Exact Distance Likelihood** | `0.059 s` | `0.009 s` |
| **Feature Assembly (`cKDTree`)** | `0.081 s` | `0.073 s` |
| **PostgreSQL `COPY` Write** | `1.452 s` | `1.505 s` |
| **Total Wall-Clock Time** | **`33.861 s`** (`< 60s` Pass) | **`20.720 s`** (`< 60s` Pass) |

---

## 2. IR1 / O4 Compatibility & Realism Upgrades Implemented

1. **Unified Alert Ingestion (`src/alert/voevent_parser.py`):** Parses both **IGWN/LVK O4 & IR1 GCN Kafka JSON** (`igwn.gwalert` with Base64-encoded embedded sky maps) and **legacy O3 VOEvent XML**.
2. **Native `NUNIQ` MOC + Arbitrary Flat HEALPix (`src/alert/skymap_parser.py`):** Decodes `UNIQ` multi-order pixels directly via `astropy-healpix` (`BSD-3-Clause`, zero GPL embedding) and projects credible cells onto `NSIDE=512` `RING` indices.
3. **Exact Singer et al. (2016) 3D Likelihood + Photo-$z$ Error Convolution (`src/crossmatch/distance_filter.py`):** Evaluates $p(d \mid \hat{n}) \propto d^2\,\text{DISTNORM}\,\mathcal{N}(d \mid \mu, \sigma_{\text{eff}})$ with $\sigma_{\text{eff}} = \sqrt{\sigma_{\text{GW}}^2 + \sigma_{d,\text{gal}}^2}$.
4. **Local Neighbor Density & Luminosity Dominance (`src/crossmatch/feature_assembler.py`):** Vectorized `scipy.spatial.cKDTree` 1 Mpc projected neighbor density + `NSIDE=64` tile luminosity dominance.
