# GravLens-MMA: System Architecture Specification

This document defines the high-level architecture of GravLens-MMA, describing its three core layers, the interfaces between them, the fallback execution cascade, and the asynchronous agent topology.

---

## 1. High-Level Architectural Flow

```mermaid
graph TD
    %% Layer 1: Ingestion & Spatial Warehousing
    subgraph Layer 1: Data & Ingestion
        Kafka[LVK GCN Kafka Alert] -->|Kafka Event| Ingest[FastAPI Alert Ingestion]
        Ingest -->|Retrieve FITS| Fits[HEALPix Sky Map FITS]
        Fits -->|3D Spatial Query| PG[(PostgreSQL + pgSphere)]
        Catalog[GLADE+ Galaxy Catalog] -->|Ingested & Spatial Indexed| PG
        Mask[Completeness Surface Mask] -->|Anisotropic Completeness| PG
    end

    %% Layer 2: Modeling & Inference
    subgraph Layer 2: Modeling & Inference
        PG -->|Candidate Set| Features[Feature Engineering Module]
        Features -->|Flat Feature Vector| XGB[XGBoost LambdaRank Baseline]
        Features -->|Bipartite Graph| HGNN[Spatial Bipartite HGNN]
        Features -->|Direct Terms| Heuristic[Classical Heuristic Baseline]
    end

    %% Layer 3: Decision & Scheduling
    subgraph Layer 3: Decision & Scheduling
        HGNN -->|Ranked Candidates| Cascade{Fallback Cascade}
        XGB -->|Ranked Candidates| Cascade
        Heuristic -->|Ranked Candidates| Cascade
        Cascade -->|Selected Candidates| Observe[Observability & Slew Filter]
        Observe -->|LP Formulation| Solver[BIP Scheduling Solver]
        Solver -->|Structured Plan| Output[FastAPI Results Payload]
        Output -->|Trigger Post-Event| LangGraph[Asynchronous LangGraph Workers]
    end
```

---

## 2. The Three System Layers

### Layer 1: Data & Ingestion Layer

This layer is responsible for persistent spatial data warehousing and high-throughput real-time ingestion of GW alert notices.

* **PostgreSQL + pgSphere Spatial Warehouse**: Ingests and stores the 22 million galaxies of the GLADE+ catalog. Galaxy positions are stored as spherical coordinate points (`spoint`) to enable sub-second angular queries.
* **HEALPix Indexing (NSIDE 64 & 512)**: Every galaxy is mapped to HEALPix pixel indices at NSIDE 64 (coarse spatial bins for completeness masking and GNN tiling) and NSIDE 512 (fine spatial indexing matching GW probability pixels).
* **Anisotropic Completeness Masking**: Builds a dynamic 2D completeness surface (indexed by NSIDE 64 pixel and 50 Mpc distance shells) by comparing observed B-band luminosity density with the expected density from the Schechter luminosity function.
* **Alert Processing & 3D Spatial Cross-Matching**:
  1. Consumer listens to GCN Kafka stream.
  2. Parses sky map FITS and extracts the Gaussian distance posterior parameters.
  3. Spatially filters galaxies within the 99% credible HEALPix pixels.
  4. Discards galaxies whose luminosity distance falls outside the $\pm 3\sigma$ distance posterior window for their containing pixel.

### Layer 2: Modeling & Inference Layer

Exposes models that assign scalar priority scores to candidate galaxies to generate a total ordering of candidates.

* **Classical Heuristic Baseline**: Computes the Singer et al. 2016 score without learned parameters:
  $$
  \text{Score}(i, e) = P_{\text{GW}}(\text{pixel}_i) \times \mathcal{N}(d_i | \mu_{\text{dist}}, \sigma_{\text{dist}}) \times \frac{L_{B,i}}{\sum_{j \in \mathcal{C}_e} L_{B,j}}
  $$
* **XGBoost tabular baseline**: Trained on flat candidate feature vectors using the pairwise LambdaRank objective to optimize ranking metrics (MRR/HR@10).
* **Bipartite Heterogeneous GNN**: Constructs a bipartite graph for each event containing:
  * **Galaxy Nodes**: Carrying galaxy-level features (pixel probability, distance likelihood, completeness fraction).
  * **Tile Nodes**: Representing NSIDE 64 pixels containing at least one candidate, carrying aggregated features (sum of probability mass, total B-band luminosity, candidate count).
  * **Edges**: Connecting galaxy nodes to their containing tile, carrying edge features (luminosity fraction, angular offset to tile centroid).
  * **Message Passing**: Performs two rounds of message passing (Galaxy $\rightarrow$ Tile $\rightarrow$ Galaxy) to contextually adjust rankings based on local neighborhood density and competition.

### Layer 3: Decision & Scheduling Layer

Transforms candidate rankings into observable coordinates, optimizes observing plans, and manages asynchronous post-event analytics.

* **FastAPI Service**: Serves as the user interface, routing live alerts, monitoring pipeline health, and returning finalized lists under a 60-second execution time SLA.
* **Observability & Slew Cost Filtering**: Filters candidates based on telescope coordinate constraints (altitude $> 25^\circ$, moon separation $> 30^\circ$) using `astropy` coordinate transforms. Estimates slew time costs based on angular separation and telescope-specific slew rates.
* **Binary Integer Programming (BIP) Solver**: Formulates the sequence scheduling problem as a binary optimization task to maximize kilonova detectability (weighted by Kasen et al. model light curves) within a fixed telescope time budget:
  $$
  \max \sum_{i=1}^{M} \sum_{t=1}^{T} x_{i,t} \cdot \text{HGNN\_Score}_i \cdot \text{Detectability}(i, t)
  $$

  Subject to:* Single observation per target constraints.
  * Slewing time feasibility constraints.
  * Time window boundary constraints.
* **Asynchronous LangGraph Workers**: Operating off the critical path, coordinates LLM and database agents to:
  1. Retrieve high-energy literature contexts via RAG (arXiv astro-ph.HE).
  2. Parse GCN circulars at $+72$ hours to identify reported counterpart positions.
  3. Run retrospective performance matches to log actual model hits/misses.
  4. Generate standard GCN report draft summaries.

---

## 3. Fallback Execution Cascade

To guarantee high availability and operational reliability under real-time constraints, the system implements a strict, automated fallback execution cascade when errors occur.

```mermaid
stateDiagram-v2
    [*] --> HGNN_Inference : Alert Received
    HGNN_Inference --> Format_Schedule : Success
    HGNN_Inference --> XGB_Inference : GNN Failure (Timeout/OOM/Model Error)
    XGB_Inference --> Format_Schedule : Success
    XGB_Inference --> Heuristic_Inference : XGBoost Failure (Feature Incompleteness)
    Heuristic_Inference --> Format_Schedule : Success
    Heuristic_Inference --> Fallback_Classical_Approximation : Direct FITS Retrieval Failure
    Fallback_Classical_Approximation --> Format_Schedule : Success (Using Gaussian approximation)
    Fallback_Classical_Approximation --> Failed : All Layers Infeasible
    Format_Schedule --> [*]
```

* **HGNN Tier**: The production standard model. If graph construction times out, GNN layers fail to converge, or CUDA Out-Of-Memory errors occur, execution immediately cascades down.
* **XGBoost Tier**: A flat-tabular model requiring no graph structures. If feature extraction fails due to missing coordinates or incomplete catalog values, the engine cascades further.
* **Classical Heuristic Tier**: Fully deterministic, parameter-free formula computed directly from the sky map probability arrays and distance posteriors.
* **Fallback Classical Approximation**: If the FITS sky map itself cannot be retrieved due to network failures or server outages, a coarse-grained localization sky map is synthesized from the VOEvent text parameters using a spherical Gaussian approximation, allowing the heuristic to produce a basic schedule.

Every response payload and schedule output contains a `model_tier_used` and a `ranking_score_used` field to maintain lineage tracking and metadata audits.

---

## 4. Asynchronous LangGraph Agent Topology

The LangGraph network runs in an independent thread/process worker pool once the critical real-time fastapi response has resolved.

```mermaid
graph LR
    Trigger[FastAPI Job Resolved] --> RAG[arXiv RAG Context Node]
    Trigger --> Log[Performance Logger Node]
    Log --> GCN[astroquery GCN Retrospective Node]
    GCN --> Match[Counterpart Matcher Node]
    RAG --> Draft[GCN Draft Report Generator Node]
    Match --> Draft
    Draft --> Human[Human-in-the-Loop Review Gate]
```

* **arXiv RAG Context Node**: Queries local vector stores embedding astro-ph abstracts since 2017 to summarize physical characteristics of historically similar counterparts.
* **Performance Logger Node**: Commits candidate tables and model scores to the SQL database.
* **astroquery GCN Retrospective Node**: Polls GCN Kafka streams 72 hours after trigger to find astronomical reports matching the current event ID.
* **Counterpart Matcher Node**: Computes positional coincidence (within $30''$ angular separation) between reported transient locations and ranked GLADE+ galaxies.
* **GCN Draft Report Generator Node**: Combines structured pipeline outputs and RAG context to draft a natural language announcement. Passes the artifact through a review gate requiring human clearance before external publication.
