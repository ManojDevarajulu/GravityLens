# GravLens-MMA: Relational Database Schema Specification

This document defines the schema of the PostgreSQL database used as the spatial warehouse and transactional store for GravLens-MMA. The database utilizes the `pgSphere` extension for spherical geometry calculations.

---

## 1. Entity-Relationship Overview

```mermaid
erDiagram
    galaxy ||--o{ candidate : "identified as candidate"
    event ||--o{ candidate : "hosts candidates"
    galaxy ||--o{ observation_schedule : "scheduled target"
    event ||--o{ observation_schedule : "schedules target for"
    galaxy ||--o{ retrospective : "matched counterpart host"
    event ||--o{ retrospective : "has retrospective review"

    galaxy {
        integer galaxy_id PK
        float ra
        float dec
        spoint coords
        float redshift
        char redshift_type
        float luminosity_distance_mpc
        float luminosity_distance_err_mpc
        float b_band_luminosity_solar
        integer b_band_luminosity_missing
        float stellar_mass_proxy_solar
        integer healpix_nside64
        integer healpix_nside512
        float completeness_fraction
        float completeness_uncertainty
        integer high_completeness_uncertainty_flag
        integer extinction_flag
        varchar source_survey
    }
    event {
        varchar event_id PK
        timestamp alert_received_utc
        varchar skymap_file_path
        integer skymap_nside
        float distance_mode_mpc
        float distance_sigma_mpc
        float localization_area_a90_deg2
        float localization_area_a95_deg2
        float p_bns
        float p_nsbh
        float p_bbh
        float p_terrestrial
        varchar pipeline_status
        float credible_level_used
        int candidates_matched
    }
    candidate {
        integer candidate_id PK
        varchar event_id FK
        integer galaxy_id FK
        float gw_pixel_probability
        float distance_likelihood_score
        float joint_localization_score
        float luminosity_dominance
        float distance_ratio
        float local_galaxy_number_density
        float classical_score
        integer classical_rank
        float xgboost_score
        integer xgboost_rank
        float hgnn_score
        integer hgnn_rank
        integer true_host_flag
    }
    observation_schedule {
        integer schedule_id PK
        varchar event_id FK
        integer galaxy_id FK
        varchar observatory_id
        timestamp scheduled_start_utc
        float airmass_at_scheduled_time
        float slew_time_from_previous_seconds
        float recommended_exposure_time_seconds
        varchar model_tier_used
        float ranking_score_used
    }
    retrospective {
        integer retrospective_id PK
        varchar event_id FK
        integer matched_galaxy_id FK
        integer counterpart_reported
        float counterpart_ra
        float counterpart_dec
        integer classical_rank_of_host
        integer xgboost_rank_of_host
        integer hgnn_rank_of_host
        varchar ground_truth_source
    }
```

---

## 2. Table Schemas

### 2.1. `galaxy` Table

Stores the galaxy catalog properties (populated during Phase 1 ingestion from GLADE+).

```sql
CREATE TABLE galaxy (
    galaxy_id SERIAL PRIMARY KEY,
    ra DOUBLE PRECISION NOT NULL,
    dec DOUBLE PRECISION NOT NULL,
    coords spoint NOT NULL, -- pgSphere spherical point type
    redshift DOUBLE PRECISION,
    redshift_type CHAR(1), -- 's' for spectroscopic, 'p' for photometric, NULL for unknown
    luminosity_distance_mpc DOUBLE PRECISION,
    luminosity_distance_err_mpc DOUBLE PRECISION,
    b_band_luminosity_solar DOUBLE PRECISION,
    b_band_luminosity_missing INT2 NOT NULL DEFAULT 0, -- 1 if missing, 0 if populated
    stellar_mass_proxy_solar DOUBLE PRECISION,
    healpix_nside64 INT4 NOT NULL,
    healpix_nside512 INT4 NOT NULL,
    completeness_fraction DOUBLE PRECISION NOT NULL,
    completeness_uncertainty DOUBLE PRECISION,
    high_completeness_uncertainty_flag INT2 DEFAULT 0,
    extinction_flag INT2 NOT NULL, -- 1 if |latitude| < 10 degrees, else 0
    source_survey VARCHAR(32)
);
```

**Indexes:**

* `idx_galaxy_nside512`: `CREATE INDEX idx_galaxy_nside512 ON galaxy(healpix_nside512);` (Optimizes spatial pixel matching).
* `idx_galaxy_nside64`: `CREATE INDEX idx_galaxy_nside64 ON galaxy(healpix_nside64);` (Optimizes completeness lookups).
* `idx_galaxy_coords_gist`: `CREATE INDEX idx_galaxy_coords_gist ON galaxy USING gist(coords);` (Optimizes spherical pgSphere queries).

---

### 2.2. `event` Table

Stores gravitational wave alert metrics received from LVK (populated during Phase 2).

```sql
CREATE TABLE event (
    event_id VARCHAR(16) PRIMARY KEY, -- e.g., 'GW230529'
    alert_received_utc TIMESTAMP WITH TIME ZONE NOT NULL,
    skymap_file_path VARCHAR(512) NOT NULL,
    skymap_nside INT4 NOT NULL,
    distance_mode_mpc DOUBLE PRECISION NOT NULL,
    distance_sigma_mpc DOUBLE PRECISION NOT NULL,
    localization_area_a90_deg2 DOUBLE PRECISION,
    localization_area_a95_deg2 DOUBLE PRECISION,
    p_bns DOUBLE PRECISION NOT NULL,
    p_nsbh DOUBLE PRECISION NOT NULL,
    p_bbh DOUBLE PRECISION NOT NULL,
    p_terrestrial DOUBLE PRECISION NOT NULL,
    pipeline_status VARCHAR(16) NOT NULL DEFAULT 'received', -- 'received', 'processing', 'complete', 'retracted', 'failed'
    credible_level_used DOUBLE PRECISION,
    candidates_matched INT4
);
```

---

### 2.3. `candidate` Table

Stores the calculated candidate metrics for a specific event notice (populated during Phase 2 & 3).

```sql
CREATE TABLE candidate (
    candidate_id SERIAL PRIMARY KEY,
    event_id VARCHAR(16) REFERENCES event(event_id) ON DELETE CASCADE,
    galaxy_id INTEGER REFERENCES galaxy(galaxy_id) ON DELETE CASCADE,
    gw_pixel_probability DOUBLE PRECISION NOT NULL,
    distance_likelihood_score DOUBLE PRECISION NOT NULL,
    joint_localization_score DOUBLE PRECISION NOT NULL,
    luminosity_dominance DOUBLE PRECISION NOT NULL,
    distance_ratio DOUBLE PRECISION NOT NULL,
    local_galaxy_number_density DOUBLE PRECISION NOT NULL,
    classical_score DOUBLE PRECISION,
    classical_rank INT4,
    xgboost_score DOUBLE PRECISION,
    xgboost_rank INT4,
    hgnn_score DOUBLE PRECISION,
    hgnn_rank INT4,
    true_host_flag INT2 DEFAULT 0 -- 1 if injected true host, else 0
);
```

**Indexes:**

* `idx_candidate_event_galaxy`: `CREATE UNIQUE INDEX idx_candidate_event_galaxy ON candidate(event_id, galaxy_id);`
* `idx_candidate_ranks`: `CREATE INDEX idx_candidate_ranks ON candidate(event_id, hgnn_rank) WHERE hgnn_rank IS NOT NULL;`

---

### 2.4. `observation_schedule` Table

Stores the output sequence of observation runs computed by the linear programming solver (populated during Phase 6).

```sql
CREATE TABLE observation_schedule (
    schedule_id SERIAL PRIMARY KEY,
    event_id VARCHAR(16) REFERENCES event(event_id) ON DELETE CASCADE,
    galaxy_id INTEGER REFERENCES galaxy(galaxy_id) ON DELETE CASCADE,
    observatory_id VARCHAR(32) NOT NULL, -- e.g., 'Keck', 'ZTF'
    scheduled_start_utc TIMESTAMP WITH TIME ZONE NOT NULL,
    airmass_at_scheduled_time DOUBLE PRECISION NOT NULL,
    slew_time_from_previous_seconds DOUBLE PRECISION NOT NULL,
    recommended_exposure_time_seconds DOUBLE PRECISION NOT NULL,
    model_tier_used VARCHAR(16) NOT NULL, -- e.g., 'hgnn', 'xgboost', 'classical', 'fallback_classical'
    ranking_score_used DOUBLE PRECISION NOT NULL
);
```

---

### 2.5. `retrospective` Table

Stores the results of asynchronous counterpart searches processed at +72 hours (populated during Phase 7).

```sql
CREATE TABLE retrospective (
    retrospective_id SERIAL PRIMARY KEY,
    event_id VARCHAR(16) REFERENCES event(event_id) ON DELETE CASCADE,
    matched_galaxy_id INTEGER REFERENCES galaxy(galaxy_id) ON DELETE SET NULL,
    counterpart_reported INT2 NOT NULL DEFAULT 0, -- 1 if counterpart detected, 0 if not
    counterpart_ra DOUBLE PRECISION,
    counterpart_dec DOUBLE PRECISION,
    classical_rank_of_host INT4,
    xgboost_rank_of_host INT4,
    hgnn_rank_of_host INT4,
    ground_truth_source VARCHAR(256)
);
```
