# 📋 GravLens-MMA: Interactive Tasks Board

This checklist tracks the implementation progress of all GravLens-MMA pipeline phases. Use `[ ]` for uncompleted tasks, `[/]` for in-progress tasks, and `[x]` for completed tasks.

---

## 🔍 Phase 0: Research Design & Metrics Framework

- [x] Finalize research design document specifying baseline heuristics and gate criteria
- [x] Lock metrics specification document detailing HR@K, MRR, Median Rank, and OBR
- [x] Establish database relational schema mapping for PostgreSQL
- [x] Define spatial graph schema node/edge features and message passing route contracts
- [x] Map Data Dictionary fields, coordinate frames, and cosmological constants
- [x] Create experiment tracking log templates for future modeling runs
- [x] Setup repository `.gitignore` and `README.md`
- [x] Initialize Git repository and stage initial files

---

## 🛢️ Phase 1: Spatial Warehouse & Completeness Masking

- [ ] Configure PostgreSQL database and enable `pgSphere` extensions
- [ ] Implement ingestion script to parse and load 22 million GLADE+ catalog rows
- [ ] Map J2000 RA/Dec positions to pgSphere spherical points (`spoint`)
- [ ] Compute and index HEALPix indices (NSIDE 64 and NSIDE 512 RING order) per galaxy
- [ ] Implement Schechter luminosity function-based expected density estimator
- [ ] Build anisotropic completeness mapping pipeline across 50 Mpc distance shells
- [ ] Run surface interpolation to attach `completeness_fraction` values to all galaxies
- [ ] Generate database indexes on coordinate, HEALPix, and completeness fields
- [ ] Export completeness mask HEALPix FITS validation file

---

## 🛰️ Phase 2: Live Alert Stream & 3D Spatial Cross-Matching

- [ ] Set up GCN Kafka stream consumer subscribed to LVK alert notices
- [ ] Implement VOEvent XML parsing to extract event metadata and sky map URLs
- [ ] Build multiresolution FITS retriever with exponential backoff and caching
- [ ] Implement HEALPix pixel degradation utility (NSIDE 1024 to NSIDE 512 ud_grade)
- [ ] Construct Stage 1 spatial query selecting candidates within 99% credible pixels
- [ ] Construct Stage 2 distance query filtering candidates within $\pm 3\sigma$ pixel-specific distance Gaussians
- [ ] Implement initial candidate feature extraction (raw probability, distance likelihood)
- [ ] Build automated retraction clean-up handler to invalidate retracted events

---

## 📊 Phase 3: Immediate Tabular & Classical Baselines

- [ ] Implement parameters-free Classical Heuristic ranking score formula
- [ ] Build feature engineering pipeline for candidate sets (luminosity dominance, distance ratios, neighbor density)
- [ ] Set up XGBoost pairwise ranking model utilizing LambdaRank loss
- [ ] Implement strict event-level cross-validation script (guaranteeing zero cross-event leakage)
- [ ] Execute hyperparameter search and register baselines in `experiments.md`
- [ ] **Phase 3 Gate Check**: Verify XGBoost improves HR@10 over Heuristic by $\ge 5\%$

---

## 🧪 Phase 4: Robust Simulation & Out-of-Distribution Stress Testing

- [ ] Configure COMPAS binary population synthesis simulation scripts
- [ ] Implement synthetic merger host galaxy mapping weighted by star formation proxies
- [ ] Build BAYESTAR fast localization simulation scripts for mock events
- [ ] Generate nominal training set population
- [ ] Generate held-out in-distribution test set population
- [ ] Generate three out-of-distribution stress test populations (varying delay time, host morphology, and masses)

---

## 🧬 Phase 5: Spatial Heterogeneous Graph Neural Network

- [ ] Implement Galaxy-Tile bipartite graph construction using PyTorch Geometric
- [ ] Set up GNN feature encoders for galaxy nodes, tile nodes, and edges
- [ ] Implement 2-round heterogeneous convolutions (Tile-to-Galaxy and Galaxy-to-Tile message passing)
- [ ] Set up GNN listwise ranking loss (LambdaRank adaptation)
- [ ] Implement GNN training and validation loop with event-level batching
- [ ] **Phase 5 Gate Check**: Verify GNN improves over XGBoost by $\ge 5\%$ on in-distribution test
- [ ] **Phase 5 Stress Gate Check**: Verify GNN degradation is $\le 15\%$ across all OOD stress populations
- [ ] Perform ablation study removing GNN edge features, tile nodes, and message passing rounds

---

## 🎯 Phase 6: Deterministic Scheduling & Operational Post-Processing

- [ ] Implement coordinate elevation and airmass filters using `astropy` altitude-azimuth methods
- [ ] Build geographic observatory constraint filters and moon proximity avoidance calculator
- [ ] Implement angular distance-to-slew-time translation cost models
- [ ] Formulate Binary Integer Program (BIP) sequence solver maximizing targets weighted by Kasen kilonova light curves
- [ ] Integrate scipy/HiGHS solvers and run sequence optimization tests
- [ ] Build constraint relaxation cascade handling infeasible scheduling bounds
- [ ] Format scheduler sequence outputs into structured observation target files

---

## 🔌 Phase 7: FastAPI Core & Asynchronous LangGraph Agents

- [ ] Implement FastAPI server with `/alert`, `/status`, and `/results` endpoints
- [ ] Build automated fallback execution cascade controller (HGNN $\rightarrow$ XGBoost $\rightarrow$ Heuristic $\rightarrow$ Gaussian approximation)
- [ ] Configure RAG vector database indexing arXiv high-energy abstracts since 2017
- [ ] Implement asynchronous LangGraph agent network nodes:
  - [ ] arXiv RAG literature context summarizer node
  - [ ] retrospective counterpart matching query node (+72 hours astroquery GCN poll)
  - [ ] performance database logger node
  - [ ] natural language report generator node
- [ ] Set up human-in-the-loop review gate for report approval
