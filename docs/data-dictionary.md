# GravLens-MMA: Data Dictionary

## Purpose and Scope

This document defines every field name, data type, unit, coordinate system, and source specification for all data artifacts produced or consumed by GravLens-MMA across all pipeline phases. All source modules must use the field names defined here exactly as written. No synonyms, abbreviations not listed here, or renamed versions of these fields are permitted in any database table, parquet file, configuration file, or model input tensor. Any new field introduced by any phase must be added to this document before the code that produces or consumes it is written.

The coordinate system convention for all sky positions is the International Celestial Reference System, with right ascension and declination expressed in decimal degrees using the J2000.0 epoch. Distance values are always luminosity distances in megaparsecs assuming a flat LCDM cosmology with H0 equal to 67.4 kilometers per second per megaparsec and matter density parameter Omega_m equal to 0.315, consistent with Planck 2018 results. HEALPix pixel indices use the RING ordering scheme throughout the pipeline unless explicitly noted otherwise.

```mermaid
erDiagram
    GALAXY {
        integer galaxy_id PK
        float ra
        float dec
        float redshift
        float luminosity_distance_mpc
        float b_band_luminosity_solar
        integer healpix_nside512
        float completeness_fraction
    }
    EVENT {
        varchar event_id PK
        timestamp alert_received_utc
        float distance_mode_mpc
        float localization_area_a90_deg2
        float p_bns
    }
    CANDIDATE {
        integer candidate_id PK
        varchar event_id FK
        integer galaxy_id FK
        float gw_pixel_probability
        float distance_likelihood_score
        integer classical_rank
        integer hgnn_rank
    }
    OBSERVATION_SCHEDULE {
        integer schedule_id PK
        varchar event_id FK
        integer galaxy_id FK
        varchar observatory_id
        timestamp scheduled_start_utc
        float recommended_exposure_time_seconds
    }
    RETROSPECTIVE {
        integer retrospective_id PK
        varchar event_id FK
        integer matched_galaxy_id FK
        integer counterpart_reported
        float counterpart_ra
        float counterpart_dec
    }
  
    EVENT ||--o{ CANDIDATE : "hosts candidates"
    GALAXY ||--o{ CANDIDATE : "identified as candidate"
    EVENT ||--o{ OBSERVATION_SCHEDULE : "schedules target for"
    GALAXY ||--o{ OBSERVATION_SCHEDULE : "scheduled target"
    EVENT ||--o{ RETROSPECTIVE : "has retrospective review"
    GALAXY ||--o{ RETROSPECTIVE : "matched counterpart host"
```

---

## Section 1: Galaxy Catalog Fields

These fields originate from the GLADE+ catalog and are populated during Phase 1 ingestion. They are stored in the galaxy table of the PostgreSQL warehouse and attached to galaxy nodes in the HGNN graph.

### galaxy_id

Type: integer, auto-incrementing serial primary key. Source: assigned at ingestion time. Description: unique internal identifier for each galaxy object in the warehouse. This identifier is stable across pipeline runs and is the canonical reference used in all foreign key relationships in the candidate, observation schedule, and retrospective tables.

### ra

Type: float, degrees. Range: 0.0 to 360.0. Source: GLADE+ catalog column RA. Description: right ascension of the galaxy in decimal degrees in the ICRS J2000.0 frame. No transformations are applied to this value during ingestion.

### dec

Type: float, degrees. Range: negative 90.0 to positive 90.0. Source: GLADE+ catalog column Dec. Description: declination of the galaxy in decimal degrees in the ICRS J2000.0 frame. No transformations are applied to this value during ingestion.

### redshift

Type: float, dimensionless. Range: 0.0 to approximately 0.5 for the GLADE+ working range. Source: GLADE+ catalog column z. Description: spectroscopic or photometric redshift of the galaxy. Spectroscopic redshifts are preferred and flagged separately by the redshift_type field. Entries with missing redshifts are retained in the catalog but flagged and excluded from distance-dependent computations.

### redshift_type

Type: character, single character. Values: s for spectroscopic, p for photometric, null for unknown. Source: GLADE+ catalog provenance flags. Description: indicates the measurement type of the redshift value. Spectroscopic redshifts have significantly lower uncertainty and are treated differently from photometric estimates in the distance likelihood computation.

### luminosity_distance_mpc

Type: float, megaparsecs. Source: computed during Phase 1 ingestion from redshift using astropy cosmology module with the Planck18 cosmology parameters. Description: luminosity distance derived from the galaxy's redshift under the standard cosmological model. This is the distance value used in all GW distance posterior comparisons. For galaxies with photometric redshifts, the uncertainty on this value is large and is propagated through the distance likelihood computation.

### luminosity_distance_err_mpc

Type: float, megaparsecs. Source: computed during Phase 1 from redshift uncertainty if provided, otherwise estimated from the redshift type flag. Description: one-sigma uncertainty on the luminosity distance. For spectroscopic redshifts this is typically below one megaparsec. For photometric redshifts this can exceed 30 megaparsecs and significantly broadens the distance likelihood score.

### b_band_luminosity_solar

Type: float, solar B-band luminosities. Source: computed from GLADE+ absolute B-band magnitude field using the relation L equals ten to the power of 0.4 times the difference between solar absolute B magnitude 5.36 and the galaxy's absolute B magnitude. Description: B-band luminosity of the galaxy in units of solar B-band luminosity. This is the primary galaxy prior term in the classical heuristic and the luminosity feature in all ML models. Missing values are flagged rather than imputed.

### b_band_luminosity_missing

Type: integer, binary. Values: 0 if b_band_luminosity_solar is populated, 1 if missing. Source: computed during ingestion. Description: missing value indicator for the B-band luminosity field. Models must not use b_band_luminosity_solar without first filtering on this flag or using a missingness-aware imputation strategy documented in the model specification.

### stellar_mass_proxy_solar

Type: float, solar masses. Source: computed as b_band_luminosity_solar multiplied by 1.4, the fixed mass-to-light ratio in solar units following Bell et al. 2003. Description: proxy estimate for stellar mass derived from B-band luminosity. This proxy is used in place of the GLADE+ stellar mass field because the latter is missing for a large fraction of catalog entries. The fixed mass-to-light ratio introduces systematic uncertainty but provides consistent coverage across the full catalog.

### healpix_nside64

Type: integer. Source: computed during Phase 1 ingestion using healpy's ang2pix function with NSIDE equal to 64 and RING ordering, applied to the galaxy's ra and dec. Description: HEALPix pixel index at resolution NSIDE 64 in RING ordering. This pixel assignment is used for completeness computation and for tile node assignment in the HGNN. At NSIDE 64 each pixel subtends approximately 0.84 square degrees.

### healpix_nside512

Type: integer. Source: computed during Phase 1 ingestion using healpy's ang2pix function with NSIDE equal to 512 and RING ordering. Description: HEALPix pixel index at resolution NSIDE 512 in RING ordering. This pixel assignment is used for spatial crossmatch queries against GW sky maps, which are typically provided at NSIDE 512 or degraded to NSIDE 512 during ingestion. At NSIDE 512 each pixel subtends approximately 0.013 square degrees.

### completeness_fraction

Type: float. Range: 0.0 to 1.0. Source: computed during Phase 1 completeness masking pipeline, assigned from the anisotropic completeness mask at the galaxy's healpix_nside64 pixel and distance shell. Description: estimated survey completeness at this galaxy's sky position and luminosity distance. A value of 1.0 indicates that the observed B-band luminosity density in this sky region at this distance matches the expected value from the Schechter luminosity function. A value of 0.3 indicates that only 30 percent of the expected luminosity density is recovered, implying that most galaxies in this region at this distance are missing from the catalog. This field is mandatory in all model feature vectors.

### completeness_uncertainty

Type: float. Range: 0.0 to 1.0. Source: computed during Phase 1 as the absolute difference between the completeness fractions computed under two independent luminosity function parameter sets. Description: measure of the uncertainty in the completeness estimate due to luminosity function parameter uncertainty. Pixels where this value exceeds 0.2 are flagged as high-uncertainty completeness regions.

### high_completeness_uncertainty_flag

Type: integer, binary. Values: 1 if completeness_uncertainty exceeds 0.2, 0 otherwise. Source: computed during Phase 1. Description: flag indicating that the completeness estimate for this galaxy carries significant uncertainty due to disagreement between the two luminosity function calibrations.

### extinction_flag

Type: integer, binary. Values: 1 if the absolute value of the galaxy's galactic latitude is below 10 degrees, 0 otherwise. Source: computed during Phase 1 ingestion using astropy coordinate transformation from ICRS to galactic frame. Description: flag indicating potential dust extinction affecting this galaxy's photometric measurements and the catalog completeness in its sky region. Galactic latitude is computed from ra and dec using the standard ICRS to galactic coordinate transformation.

### source_survey

Type: character varying, maximum 32 characters. Source: GLADE+ catalog provenance field. Description: abbreviated identifier of the primary survey that contributed this galaxy entry to the GLADE+ composite catalog. Common values include 2MASS for the Two Micron All Sky Survey, SDSS for the Sloan Digital Sky Survey, GWGC for the Gravitational Wave Galaxy Catalog, and HyperLEDA for the Lyon-Meudon Extragalactic Database. This field is used during completeness computation to identify survey-specific footprint boundaries and is not used as a model feature.

---

## Section 2: GW Event Fields

These fields describe a single gravitational wave alert event and are stored in the event table.

### event_id

Type: character varying, maximum 16 characters. Source: LVK GCN alert VOEvent identifier. Description: canonical identifier for the GW event following the LVK naming convention. Format is GW followed by six digits encoding year, month, and day, optionally followed by an underscore and a letter for multiple events on the same calendar date. Example: GW230529 for an event on May 29, 2023.

### alert_received_utc

Type: timestamp with time zone. Source: wall clock time at which the GCN Kafka message was received by the ingestion service. Description: the precise moment the alert was received, used for latency profiling and for anchoring time-since-merger calculations in the Phase 6 scheduler.

### skymap_file_path

Type: character varying, maximum 512 characters. Source: assigned during Phase 2 ingestion after the FITS file is fetched and stored locally. Description: absolute file system path to the locally cached BAYESTAR HEALPix FITS sky map file for this event. All subsequent pipeline stages read the sky map from this cached file rather than re-fetching from the network.

### skymap_nside

Type: integer. Source: read from the FITS header during Phase 2 ingestion. Description: HEALPix NSIDE resolution of the sky map as published. Common values are 512 and 1024. Sky maps at NSIDE 1024 are degraded to NSIDE 512 during crossmatch query construction.

### distance_mode_mpc

Type: float, megaparsecs. Source: computed during Phase 2 by finding the distance posterior mean at the maximum-probability sky map pixel. Description: the most probable luminosity distance to the GW source, used as the reference distance for normalizing the distance ratio feature and for kilonova brightness estimation in the scheduler.

### distance_sigma_mpc

Type: float, megaparsecs. Source: median of the distance posterior standard deviations across all pixels in the 90 percent credible region. Description: characteristic uncertainty on the event distance, used to define the three-sigma distance filter window during galaxy crossmatch.

### localization_area_a90_deg2

Type: float, square degrees. Source: computed during Phase 2 as the total solid angle of the minimal pixel set containing 90 percent of the sky map probability. Description: sky area of the 90 percent credible region in square degrees. Used as the primary localization quality covariate for stratified metric reporting.

### localization_area_a95_deg2

Type: float, square degrees. Source: computed during Phase 2 as the total solid angle of the minimal pixel set containing 95 percent of the sky map probability. Description: sky area of the 95 percent credible region. Reported alongside A90 for comparison with published LVK characterizations.

### p_bns

Type: float. Range: 0.0 to 1.0. Source: LVK GCN alert classification field. Description: posterior probability that the event is a binary neutron star merger. Events with p_bns below 0.05 are deprioritized for optical follow-up.

### p_nsbh

Type: float. Range: 0.0 to 1.0. Source: LVK GCN alert classification field. Description: posterior probability that the event is a neutron star black hole merger. These events may produce kilonovae but with lower probability and different ejecta properties than BNS events.

### p_bbh

Type: float. Range: 0.0 to 1.0. Source: LVK GCN alert classification field. Description: posterior probability that the event is a binary black hole merger. BBH events are not expected to produce optical counterparts and are not processed through the ranking pipeline.

### p_terrestrial

Type: float. Range: 0.0 to 1.0. Source: LVK GCN alert classification field. Description: posterior probability that the event is a terrestrial noise artifact rather than an astrophysical signal. Events with p_terrestrial above 0.5 are logged but not processed through the ranking pipeline.

### pipeline_status

Type: character varying, maximum 16 characters. Values: received, processing, complete, retracted, failed. Source: updated by the pipeline orchestration layer as the event progresses through processing stages. Description: current processing state of the event. Retracted events have their candidate sets preserved in the database but flagged as invalid for all metric computations. Retraction is final: a replayed or later alert does not change it.

### credible_level_used

Type: float, nullable. Values: 0.99 or 0.90. Source: Phase 2 crossmatch. Description: sky credible region from which candidates were drawn; 0.90 when more than 100,000 galaxies matched the 99 percent region.

### candidates_matched

Type: integer, nullable. Source: Phase 2 crossmatch. Description: galaxies matching the sky region and distance window before the 50,000 cap. A value above the stored candidate count means the set was truncated.

### candidate_id

Type: integer, auto-incrementing serial primary key. Source: assigned at insertion time. Description: unique identifier for this galaxy-event candidate record.

### event_id

Type: character varying, foreign key referencing event table. Source: populated during Phase 2 crossmatch. Description: links this candidate record to its parent GW event.

### galaxy_id

Type: integer, foreign key referencing galaxy table. Source: populated during Phase 2 crossmatch. Description: links this candidate record to the GLADE+ galaxy object.

### gw_pixel_probability

Type: float. Range: 0.0 to approximately 0.01 for typical sky map pixels. Source: read from the sky map FITS file probability array at the galaxy's healpix_nside512 pixel index. Description: the GW posterior probability density at the pixel containing this galaxy. This is the first term of the classical heuristic score.

### distance_likelihood_score

Type: float, inverse cubic megaparsecs. Range: 0.0 upwards. Source: computed during Phase 2 as DISTNORM multiplied by the Gaussian probability density of luminosity_distance_mpc given the pixel's DISTMU and the combined sky map and galaxy distance uncertainty (Phase 0 Design Amendment A1). No distance-squared factor is applied. Description: the line-of-sight part of the probability per unit volume at this galaxy.

### joint_localization_score

Type: float. Source: computed as gw_pixel_probability multiplied by distance_likelihood_score. Description: the product of the sky-plane and distance localization terms, representing the combined quality of the GW localization evidence for this galaxy as a host candidate.

### luminosity_dominance

Type: float. Range: 0.0 to 1.0. Source: computed during Phase 2 candidate assembly as the galaxy's b_band_luminosity_solar divided by the sum of b_band_luminosity_solar values across all candidates sharing the same healpix_nside64 tile. Description: the fraction of total B-band luminosity in the galaxy's tile that is concentrated in this single galaxy. A value near 1.0 indicates this galaxy dominates its tile's luminosity.

### distance_ratio

Type: float. Source: computed as the galaxy's luminosity_distance_mpc divided by the event's distance_mode_mpc. Description: normalized distance of this galaxy relative to the event's most probable distance. Values near 1.0 indicate the galaxy lies at the most probable merger distance.

### local_galaxy_number_density

Type: float, galaxies per square megaparsec. Source: computed during Phase 2 as the count of other GLADE+ galaxies within a projected angular radius corresponding to one megaparsec at the event's distance_mode_mpc, divided by the area of that circle in square megaparsecs. Description: local large-scale structure density around this candidate galaxy.

### classical_score

Type: float. Source: computed during Phase 3 baseline evaluation as gw_pixel_probability multiplied by normalized distance_likelihood_score multiplied by normalized b_band_luminosity_solar. Description: the classical heuristic ranking score for this candidate.

### classical_rank

Type: integer. Source: computed during Phase 3 as the rank of this candidate by classical_score in descending order within the event's candidate set, with rank 1 being the highest score. Description: position of this candidate in the classical heuristic ranking.

### xgboost_score

Type: float. Source: computed during Phase 3 XGBoost inference. Description: the XGBoost model's ranking score for this candidate. Higher values indicate higher predicted rank.

### xgboost_rank

Type: integer. Source: computed during Phase 3 as the rank of this candidate by xgboost_score in descending order within the event's candidate set. Description: position of this candidate in the XGBoost ranking.

### hgnn_score

Type: float. Source: computed during Phase 5 HGNN inference. Null until Phase 5 is deployed. Description: the HGNN model's ranking score for this candidate galaxy node. Higher values indicate higher predicted rank.

### hgnn_rank

Type: integer. Source: computed during Phase 5 as the rank of this candidate by hgnn_score in descending order within the event's candidate set. Null until Phase 5 is deployed. Description: position of this candidate in the HGNN ranking.

### true_host_flag

Type: integer, binary. Values: 1 if this galaxy is the injected true host, 0 otherwise, null for real events without confirmed counterparts. Source: injected during Phase 4 simulation pipeline for synthetic events, populated retrospectively for real events from the retrospective table. Description: ground truth label used for training and evaluation. This field is never used as a model input feature.

---

## Section 4: Observation Schedule Fields

These fields describe a single scheduled observation and are stored in the observation schedule table.

### schedule_id

Type: integer, auto-incrementing serial primary key.

### event_id

Type: character varying, foreign key referencing event table.

### galaxy_id

Type: integer, foreign key referencing galaxy table.

### observatory_id

Type: character varying, maximum 32 characters. Source: read from the observatory configuration file used for this scheduling run. Description: identifier for the observatory whose constraints were applied in generating this schedule. Examples: Keck, VLT-UT1, Subaru, ZTF.

### scheduled_start_utc

Type: timestamp with time zone. Source: output of the Phase 6 linear program solver. Description: the planned start time of the observation in coordinated universal time.

### airmass_at_scheduled_time

Type: float. Source: computed by the Phase 6 scheduler using astropy altitude-azimuth transformation at the scheduled start time. Description: the airmass of the target at the scheduled observation time, computed as the secant of the zenith angle. Values below 1.5 indicate good observability. Values above 2.5 indicate significantly degraded atmospheric transparency.

### slew_time_from_previous_seconds

Type: float, seconds. Source: computed by the Phase 6 scheduler as the angular separation from the previous target divided by the observatory slew rate from the configuration file. Description: estimated time required to move the telescope from the previous scheduled target to this target.

### recommended_exposure_time_seconds

Type: float, seconds. Source: computed by the Phase 6 scheduler from the estimated kilonova brightness at the event distance and time since merger, combined with the observatory instrument sensitivity from the configuration file. Description: recommended science exposure time for this observation.

### model_tier_used

Type: character varying, maximum 16 characters. Values: hgnn, xgboost, classical, fallback_classical. Source: set by the pipeline orchestration layer indicating which model's ranking was used to select and order this target. Description: records which ranking model was active when this schedule was generated, enabling post-hoc analysis of scheduling quality by model tier.

### ranking_score_used

Type: float. Source: the score from the model_tier_used that determined this target's position in the ranked list. Description: the actual numerical score that placed this target at its position in the observation sequence.

---

## Section 5: Retrospective Analysis Fields

These fields are stored in the retrospective table and are populated 72 hours after an event by the asynchronous LangGraph retrospective analysis node.

### retrospective_id

Type: integer, auto-incrementing serial primary key.

### event_id

Type: character varying, foreign key referencing event table.

### counterpart_reported

Type: integer, binary. Values: 1 if any GCN circular or Astronomer's Telegram reported a candidate optical counterpart for this event within seven days of the alert, 0 otherwise.

### counterpart_ra

Type: float, degrees. Null if no counterpart was reported. Source: extracted from GCN circulars by the retrospective analysis node. Description: right ascension of the reported optical counterpart position.

### counterpart_dec

Type: float, degrees. Null if no counterpart was reported.

### matched_galaxy_id

Type: integer, foreign key referencing galaxy table. Null if no counterpart was reported or if the counterpart position does not fall within the angular extent of any GLADE+ candidate. Source: computed by the retrospective analysis node as the nearest GLADE+ galaxy within 30 arcseconds of the reported counterpart position. Description: the GLADE+ galaxy identified as the probable host based on positional coincidence with the reported counterpart.

### classical_rank_of_host

Type: integer. Null if no host was identified. Source: the classical_rank value from the candidate table for the matched_galaxy_id in this event. Description: the rank assigned to the true host galaxy by the classical heuristic model.

### xgboost_rank_of_host

Type: integer. Null if no host was identified or if XGBoost was not run for this event.

### hgnn_rank_of_host

Type: integer. Null if no host was identified or if HGNN was not run for this event.

### ground_truth_source

Type: character varying, maximum 256 characters. Source: populated by the retrospective analysis node. Description: citation string identifying the GCN circular, Astronomer's Telegram, or published paper from which the counterpart position was extracted. Example: GCN Circular 12345, Coulter et al. 2017.

---

## Section 6: Simulation-Specific Fields

These fields appear only in synthetic event datasets generated during Phase 4 and are not present in real-event data.

### simulation_population_id

Type: character varying, maximum 32 characters. Values: nominal_train, indist_test, stress_delay, stress_morphology, stress_mass. Description: identifies which synthetic population this event was drawn from, corresponding to the five population parameter sets defined in the simulation design document.

### injected_host_galaxy_id

Type: integer, foreign key referencing galaxy table. Description: the GLADE+ galaxy into which the synthetic merger was injected. This is the ground truth label for training and evaluation. It is stored here in the simulation metadata table and propagated to the true_host_flag field in the candidate table during dataset construction.

### injection_distance_mpc

Type: float, megaparsecs. Description: the true luminosity distance of the synthetic merger, drawn from the population synthesis model.

### injection_delay_time_gyr

Type: float, gigayears. Description: the delay time between binary formation and merger for this synthetic event, drawn from the delay time distribution specified in the simulation design document.

### simulated_snr

Type: float. Description: the simulated signal-to-noise ratio of this synthetic event in the O4 detector network, used to generate the BAYESTAR sky map localization.

---

## Versioning and Change Control

This document is version-controlled in the repository. The version number appears in the document header as a date string in YYYY-MM-DD format. Any addition of a new field requires a pull request that updates this document and is reviewed before the implementing code is merged. Any removal or renaming of a field requires documenting the reason and all modules affected by the change. No field renaming is permitted mid-phase. Field names are frozen at the start of each phase and may only be changed between phases with explicit documentation of the migration.
