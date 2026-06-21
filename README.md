# 🌌 GravityLens-MMA (Multi-Messenger Astronomy)

![GravLens-MMA Header](docs/assets/logo.png)

## ⚡ Tech Stack & Phase 0 Status

| Spec | Badges |
| :--- | :--- |
| **Phase 0 Status** | ![Phase 0](https://img.shields.io/badge/Phase%200-Complete-success?style=for-the-badge&logo=gitbook&logoColor=white&color=00c853) |
| **Programming** | ![Python](https://img.shields.io/badge/Python-3.10+-blue?style=for-the-badge&logo=python&logoColor=white&color=3776AB) |
| **Spatial Database** | ![PostgreSQL](https://img.shields.io/badge/PostgreSQL-12+-blue?style=for-the-badge&logo=postgresql&logoColor=white&color=4169E1) ![pgSphere](https://img.shields.io/badge/pgSphere-extension-blue?style=for-the-badge&color=008080) |
| **Deep Learning** | ![PyTorch Geometric](https://img.shields.io/badge/PyTorch-Geometric-orange?style=for-the-badge&logo=pytorch&logoColor=white&color=EE4C2C) |
| **Scheduler** | ![SciPy/HiGHS](https://img.shields.io/badge/Scheduler-SciPy%2FHiGHS-purple?style=for-the-badge&logo=scipy&logoColor=white&color=8CAAE6) |
| **Endpoints & Agents** | ![FastAPI](https://img.shields.io/badge/API-FastAPI-emerald?style=for-the-badge&logo=fastapi&logoColor=white&color=059669) ![LangGraph](https://img.shields.io/badge/Agents-LangGraph-darkred?style=for-the-badge&logo=diagrams&logoColor=white&color=A51D24) |

---

## 🛰️ Project Overview

**GravLens-MMA** is a research platform that investigates whether a **heterogeneous graph neural network (HGNN)** operating on a bipartite galaxy-tile graph can rank the true host galaxy of binary neutron star mergers more accurately than existing flat-feature machine learning models and heuristic baselines. 

The system operates on live alert notices (VOEvents) from the LVK network, spatial-crossmatches coordinates with the GLADE+ galaxy catalog, ranks candidate hosts under catalog-incompleteness constraints, and schedules optimal telescope pointing sequences under real-time operational limits.

> [!IMPORTANT]
> **Core Scientific Driver:** Unlike most astronomy machine learning models, GravLens-MMA models catalog incompleteness as a first-class feature (`completeness_fraction`) by computing dynamic Schechter luminosity masks, preventing systematic observatory ranking biases.

---

## 🗺️ Interactive Directory Map

Click on any document below to navigate directly to the locked Phase 0 contract and specifications:

```
Source Code/
│
├── docs/                      
│   ├── 📋 Overview.md                ➔ Complete project phase-by-phase build plan
│   ├── 🔬 phase-0-research-design.md ➔ Problem framing, baseline formulations, and gate criteria
│   ├── 📐 architecture.md            ➔ Three-layer system data flows and fallback cascade
│   ├── 🔀 graph-schema.md             ➔ Bipartite HGNN node/edge features and message passing
│   ├── 🛢️ database-schema.md         ➔ pgSphere tables, primary/foreign keys, and spatial indexes
│   ├── 📊 metrics-specification.md   ➔ Mathematical metric definitions (HR@K, MRR, OBR)
│   ├── 📖 data-dictionary.md         ➔ Feature columns, units, ranges, and sources
│   └── 🧪 experiments.md             ➔ Standard experiment tracking log template
│
├── ⚙️ .gitignore                 
└── 📘 README.md                  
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
