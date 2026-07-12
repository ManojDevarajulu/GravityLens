# 🌌 GravityLens-MMA (Multi-Messenger Astronomy)

![GravLens-MMA Header](docs/assets/logo.png)

## ⚡ Tech Stack & Phase 0 Status

| Spec                         | Badges                                                                                                                                                                                                                                                    |
| :--------------------------- | :-------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **Phase 0 Status**     | ![Phase 0](https://img.shields.io/badge/Phase%200-Complete-success?style=for-the-badge&logo=gitbook&logoColor=white&color=00c853)                                                                                                                           |
| **Programming**        | ![Python](https://img.shields.io/badge/Python-3.10+-blue?style=for-the-badge&logo=python&logoColor=white&color=3776AB)                                                                                                                                      |
| **Spatial Database**   | ![PostgreSQL](https://img.shields.io/badge/PostgreSQL-12+-blue?style=for-the-badge&logo=postgresql&logoColor=white&color=4169E1) ![pgSphere](https://img.shields.io/badge/pgSphere-extension-blue?style=for-the-badge&color=008080)                           |
| **Deep Learning**      | ![PyTorch Geometric](https://img.shields.io/badge/PyTorch-Geometric-orange?style=for-the-badge&logo=pytorch&logoColor=white&color=EE4C2C)                                                                                                                   |
| **Scheduler**          | ![SciPy/HiGHS](https://img.shields.io/badge/Scheduler-SciPy%2FHiGHS-purple?style=for-the-badge&logo=scipy&logoColor=white&color=8CAAE6)                                                                                                                     |
| **Endpoints & Agents** | ![FastAPI](https://img.shields.io/badge/API-FastAPI-emerald?style=for-the-badge&logo=fastapi&logoColor=white&color=059669) ![LangGraph](https://img.shields.io/badge/Agents-LangGraph-darkred?style=for-the-badge&logo=diagrams&logoColor=white&color=A51D24) |

---

## 🛰️ Project Overview

**GravLens-MMA** is a research platform that investigates whether a **heterogeneous graph neural network (HGNN)** operating on a bipartite galaxy-tile graph can rank the true host galaxy of binary neutron star mergers more accurately than existing flat-feature machine learning models and heuristic baselines.

The system operates on live alert notices (VOEvents) from the LVK network, spatial-crossmatches coordinates with the GLADE+ galaxy catalog, ranks candidate hosts under catalog-incompleteness constraints, and schedules optimal telescope pointing sequences under real-time operational limits.

> [!IMPORTANT]
> **Core Scientific Driver:** Unlike most astronomy machine learning models, GravLens-MMA models catalog incompleteness as a first-class feature (`completeness_fraction`) by computing dynamic Schechter luminosity masks, preventing systematic observatory ranking biases.

---

## 🗺️ Project Directory Map

The detailed folder structure for the GravLens-MMA application is laid out as follows:

```
gravlens-mma/
│
├── .env.example
├── .gitignore
├── README.md
├── requirements.txt
├── pyproject.toml
│
├── docs/
│   ├── phase-0-research-design.md
│   ├── data-dictionary.md
│   ├── architecture.md
│   ├── metrics-specification.md
│   ├── database-schema.md
│   ├── completeness-masking.md
│   ├── simulation-design.md
│   ├── experiments.md
│   └── understanding-reference.md
│
├── configs/
│   ├── observatory/
│   │   ├── keck.yaml
│   │   ├── vlt.yaml
│   │   ├── subaru.yaml
│   │   └── ztf.yaml
│   ├── model/
│   │   ├── xgboost.yaml
│   │   ├── hgnn.yaml
│   │   └── classical.yaml
│   └── pipeline/
│       ├── ingestion.yaml
│       ├── crossmatch.yaml
│       └── scheduler.yaml
│
├── data/
│   ├── .gitignore
│   ├── raw/
│   │   └── .gitignore
│   ├── processed/
│   │   └── .gitignore
│   ├── catalogs/
│   │   └── .gitignore
│   └── simulation/
│       ├── nominal_train/
│       │   └── .gitignore
│       ├── indist_test/
│       │   └── .gitignore
│       ├── stress_delay/
│       │   └── .gitignore
│       ├── stress_morphology/
│       │   └── .gitignore
│       └── stress_mass/
│           └── .gitignore
│
├── scripts/
│   ├── setup_database.py
│   ├── download_glade.py
│   ├── download_skymap.py
│   ├── build_indices.py
│   ├── export_candidates.py
│   └── backfill_retrospective.py
│
├── notebooks/
│   ├── 01_catalog_exploration.ipynb
│   ├── 02_completeness_eda.ipynb
│   ├── 03_crossmatch_validation.ipynb
│   ├── 04_baseline_analysis.ipynb
│   ├── 05_hgnn_ablation.ipynb
│   └── 06_stress_test_results.ipynb
│
├── src/
│   │
│   ├── ingestion/
│   │   ├── __init__.py
│   │   ├── ingest_glade.py
│   │   ├── compute_completeness.py
│   │   ├── local_group_imputer.py
│   │   └── validators.py
│   │
│   ├── alert/
│   │   ├── __init__.py
│   │   ├── kafka_consumer.py
│   │   ├── voevent_parser.py
│   │   ├── skymap_parser.py
│   │   └── retraction_handler.py
│   │
│   ├── crossmatch/
│   │   ├── __init__.py
│   │   ├── spatial_filter.py
│   │   ├── distance_filter.py
│   │   ├── feature_assembler.py
│   │   └── candidate_writer.py
│   │
│   ├── ranking/
│   │   ├── __init__.py
│   │   ├── classical_ranker.py
│   │   ├── xgboost_ranker.py
│   │   ├── hgnn_ranker.py
│   │   └── fallback_cascade.py
│   │
│   ├── graph/
│   │   ├── __init__.py
│   │   ├── graph_builder.py
│   │   ├── node_features.py
│   │   ├── edge_features.py
│   │   └── hetero_dataset.py
│   │
│   ├── models/
│   │   ├── __init__.py
│   │   ├── hgnn_architecture.py
│   │   ├── message_passing.py
│   │   ├── ranking_head.py
│   │   └── lambda_rank_loss.py
│   │
│   ├── simulation/
│   │   ├── __init__.py
│   │   ├── population_sampler.py
│   │   ├── host_assigner.py
│   │   ├── skymap_generator.py
│   │   └── dataset_builder.py
│   │
│   ├── evaluation/
│   │   ├── __init__.py
│   │   ├── metrics.py
│   │   ├── cross_validator.py
│   │   ├── stress_tester.py
│   │   └── experiment_logger.py
│   │
│   ├── scheduler/
│   │   ├── __init__.py
│   │   ├── observability_filter.py
│   │   ├── slew_cost_calculator.py
│   │   ├── lp_scheduler.py
│   │   └── schedule_writer.py
│   │
│   ├── database/
│   │   ├── __init__.py
│   │   ├── connection.py
│   │   ├── galaxy_warehouse.py
│   │   ├── event_store.py
│   │   └── checkpoint_store.py
│   │
│   └── agents/
│       ├── __init__.py
│       ├── literature_rag.py
│       ├── performance_logger.py
│       ├── retrospective_analyzer.py
│       └── report_generator.py
│
├── api/
│   ├── __init__.py
│   ├── main.py
│   ├── dependencies.py
│   ├── routers/
│   │   ├── __init__.py
│   │   ├── alerts.py
│   │   ├── results.py
│   │   └── health.py
│   ├── schemas/
│   │   ├── __init__.py
│   │   ├── alert_schemas.py
│   │   ├── result_schemas.py
│   │   └── schedule_schemas.py
│   └── middleware/
│       ├── __init__.py
│       ├── latency_tracker.py
│       └── error_handler.py
│
├── tests/
│   ├── conftest.py
│   ├── ingestion/
│   │   ├── test_ingest_glade.py
│   │   ├── test_completeness.py
│   │   └── test_local_group_imputer.py
│   ├── alert/
│   │   ├── test_voevent_parser.py
│   │   ├── test_skymap_parser.py
│   │   └── test_retraction_handler.py
│   ├── crossmatch/
│   │   ├── test_spatial_filter.py
│   │   ├── test_distance_filter.py
│   │   └── test_feature_assembler.py
│   ├── ranking/
│   │   ├── test_classical_ranker.py
│   │   ├── test_xgboost_ranker.py
│   │   ├── test_hgnn_ranker.py
│   │   └── test_fallback_cascade.py
│   ├── graph/
│   │   ├── test_graph_builder.py
│   │   ├── test_node_features.py
│   │   └── test_edge_features.py
│   ├── scheduler/
│   │   ├── test_observability_filter.py
│   │   ├── test_slew_cost_calculator.py
│   │   └── test_lp_scheduler.py
│   ├── evaluation/
│   │   ├── test_metrics.py
│   │   └── test_cross_validator.py
│   └── api/
│       ├── test_alerts_router.py
│       ├── test_results_router.py
│       └── test_health_router.py
│
└── saved_models/
    ├── .gitignore
    ├── xgboost/
    │   ├── .gitignore
    │   └── feature_stats.json
    └── hgnn/
        ├── .gitignore
        └── feature_stats.json
```

---

## 🛠️ The Bipartite Graph Paradigm (Phase 5)

At the core of the machine learning pipeline is the GNN's bipartite heterogeneous graph representation. Instead of treating candidate galaxies independently, the model aggregates tile context to account for competition within the localized volume.

```mermaid
graph LR
    subgraph Tile Node [Tile Node: V_T]
        Tile[Tile Node: NSIDE 64 Pixel<br>- Total Probability Mass<br>- Candidate Count<br>- Total Luminosity]
    end
    subgraph Galaxy Nodes [Galaxy Nodes: V_G]
        Gal1[Galaxy 1 Node<br>- Redshift, coordinates<br>- completeness_fraction<br>- b_band_luminosity_solar]
        Gal2[Galaxy 2 Node<br>- Redshift, coordinates<br>- completeness_fraction<br>- b_band_luminosity_solar]
    end
  
    Gal1 -- Edge: Lum Frac & Offset --> Tile
    Gal2 -- Edge: Lum Frac & Offset --> Tile
  
    %% Message passing path
    Tile -. Round 1: Co-location Context .-> Gal1
    Tile -. Round 1: Co-location Context .-> Gal2
  
    Gal1 -. Round 2: Competitor Update .-> Tile
    Gal2 -. Round 2: Competitor Update .-> Tile
```

---

## 🔄 High-Availability Fallback Cascade

For real-time operational safety, if the primary inference model encounters failures, the system executes an automated fallback cascade logged with severity flags:

```text
[1. HGNN Inference Tier]
        ↓ (GNN Timeout / CUDA OOM)
[2. XGBoost Inference Tier]
        ↓ (Tabular / Feature Incompleteness)
[3. Classical Heuristic Tier]
        ↓ (LVK FITS Network Outage)
[4. Spherical Gaussian Approximation Tier]
```

---

## 🚀 Future Feature Extensions

> [!TIP]
> Future iterations of the feature engineering pipeline plan to incorporate galaxy morphology, color indices, star formation proxies, and catalog-derived stellar mass estimates as model inputs, once selection bias and completeness effects are formally understood.
