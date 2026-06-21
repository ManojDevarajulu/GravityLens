This is the right prompt. Let me build this properly.

---

# GravLens-MMA — Production-Grade Phase-by-Phase Build Plan

---

## Phase 0: Research Design & Metrics Framework

### Phase Objective

Establish the mathematical boundaries of the problem before a single line of code is written. This phase produces the formal research contract: what we are measuring, how we are measuring it, what constitutes success, and what constitutes failure. Every subsequent phase is evaluated against the artifacts produced here. Nothing in Phase 0 is aspirational — it is definitional.

### Technical Architecture & Conceptual Data Flow

The core problem is a ranking problem, not a classification problem. Given a gravitational wave event characterized by a HEALPix probability sky map and a 3D distance posterior, and given a galaxy catalog crossmatched into the localization volume, the system must produce an ordered sequence of candidate host galaxies such that the true host appears as high in the ranking as possible, within the constraints of a finite observation budget.

This framing has precise mathematical consequences. The input to any model — baseline or HGNN — is a set of candidate galaxies extracted from within the GW credible volume, each carrying a feature vector. The output is a scalar score per galaxy that induces a total ordering. The evaluation is performed against a ground truth label: which galaxy in the candidate set is the true host. In the real-data regime, this label exists for fewer than ten events globally. In the simulation regime, it is injected synthetically and must be treated with explicit distribution-shift awareness.

The formal baseline formulation must be locked here. The classical heuristic score for any galaxy candidate is the product of three terms: the gravitational wave sky map probability at the pixel containing that galaxy, the probability that the galaxy lies within the event's 3D distance posterior given the galaxy's redshift-derived distance, and a galaxy prior term proportional to the B-band luminosity of the galaxy. This formulation is directly derived from the Singer et al. 2016 framework underlying BAYESTAR and implemented in tools like gwemopt. Every model built in later phases is measured against this exact formulation as the floor.

The evaluation metrics must be defined with their exact mathematical meaning locked before any data is seen, to prevent post-hoc metric selection.

Hit Rate at K, written HR@K, measures the fraction of test events for which the true host galaxy appears within the top K ranked candidates. For this project, K equals 5 and K equals 10 are the primary targets. The choice of K reflects realistic observation budgets: a typical follow-up campaign can reasonably observe 5 to 10 high-priority targets before the kilonova fades below detection threshold.

Mean Reciprocal Rank, written MRR, is the mean over all test events of the reciprocal of the rank position of the true host. A true host ranked first contributes 1.0, ranked second contributes 0.5, ranked fifth contributes 0.2. MRR is sensitive to where in the list the correct answer appears, not just whether it appears in the top K.

Median Rank measures the median position of the true host across all test events. Unlike MRR it is robust to outlier events where the host is ranked extremely poorly due to catalog incompleteness.

A95 is the 95th percentile sky area in square degrees of the GW localization region, included as a covariate in all evaluations. Models should be evaluated separately on well-localized events (A95 below 200 square degrees) and poorly-localized events (A95 above 500 square degrees), because the problem difficulty is fundamentally different in these regimes.

Observation Budget Recovery measures what fraction of the 3D credible volume is covered within the first N observed galaxies. This is a coverage metric rather than a ranking metric and is specifically relevant for events where the true host is unknown — which is the majority of real events.

The research contract must specify two explicit failure conditions. First, if the XGBoost baseline built in Phase 3 does not improve over the classical heuristic by a statistically meaningful margin on HR@10 across the simulation test set, the GNN hypothesis should be considered weakly motivated and Phase 5 should be deprioritized in favor of better feature engineering. Second, if the HGNN built in Phase 5 does not improve over the XGBoost baseline by at least five percentage points on HR@10 on the held-out simulation test set, the HGNN should not be promoted to the operational pipeline.

### Concrete Deliverables

A research design document specifying the problem framing, all metric definitions with formulas written in plain mathematical notation, the formal baseline formulation, and both failure conditions. A metrics specification document enumerating every evaluation metric, its formula, the test set size it will be applied to, and the threshold required to declare model improvement. An experiment tracking schema specifying what metadata — event identifier, localization area, distance estimate, model version, all metric values — must be logged for every experiment run. A repository structure document defining the top-level directory layout, module boundaries, and naming conventions for all phases. A data dictionary defining every field name, unit, and coordinate system convention that will appear in any data artifact, enforced from Phase 1 onward.

### Risks & Mitigation Strategies

The primary risk in Phase 0 is metric inflation through post-hoc selection. If evaluation metrics are not formally locked before any model sees training data, there is a strong temptation to select metrics on which a given model performs best. Mitigation: the metrics document is version-controlled and timestamped before Phase 1 begins, and any proposed metric change after that point requires an explicit written justification committed to the repository.

A secondary risk is setting HR@K thresholds that are either trivially achievable or unrealistically high given catalog completeness constraints. The classical heuristic on O3 events achieves roughly HR@10 in the range of 30 to 50 percent depending on distance and localization area. Thresholds should be calibrated against published gwemopt performance on historical events, not set arbitrarily.

---

## Phase 1: Spatial Warehouse & Completeness Masking

### Phase Objective

Ingest the complete GLADE+ galaxy catalog into a spatially indexed database capable of sub-second angular crossmatches, and compute an explicit anisotropic completeness mask for every galaxy node that will serve as a mandatory feature in all downstream models. Completeness masking is not optional and is not deferred. It is the primary deliverable of this phase. A system that ranks galaxies without knowing how complete the catalog is in each sky region is a system with an unquantified and uncontrollable bias.

### Technical Architecture & Conceptual Data Flow

GLADE+ arrives as a flat tabular catalog containing approximately 22 million objects with columns for right ascension, declination, redshift, luminosity distance, B-band luminosity, K-band luminosity, stellar mass estimate, and source provenance flags indicating which underlying survey contributed each entry. The first architectural decision is the storage and indexing layer.

The catalog must be loaded into a PostgreSQL database with the pgSphere extension, which provides native spherical geometry types and operators. Every galaxy is stored with its sky position represented as a spherical point type in the pgSphere schema, enabling angular separation queries using native spherical operators without coordinate system conversions at query time. Additionally, every galaxy is assigned a HEALPix pixel index at resolution NSIDE 64 and NSIDE 512 using the healpy library during ingestion. The NSIDE 64 index is used for coarse spatial binning and completeness computation. The NSIDE 512 index is used for fine-grained crossmatching with GW sky map pixels. Both indices are stored as integer columns with database indices built on them at ingestion time, enabling pixel-based range queries that avoid full table scans.

The completeness masking computation is the mathematically critical component. GLADE+ is a composite catalog assembled from multiple source surveys including 2MASS, HyperLEDA, SDSS, and GWGC among others. Each survey has a distinct angular footprint, depth limit, and completeness as a function of apparent magnitude and sky position. A galaxy at 300 Mpc in the galactic plane may be absent from the catalog not because it does not exist but because survey coverage there is poor. A model that treats absence as evidence of absence will systematically underrank candidates in poorly-covered regions.

The completeness computation proceeds as follows. For each HEALPix pixel at NSIDE 64, which subtends roughly 55 square degrees, we compute the observed B-band luminosity density by summing the B-band luminosities of all galaxies in that pixel within a fixed reference distance of 100 Mpc, where GLADE+ is known to be highly complete. We then compare this observed luminosity density against the expected luminosity density derived from the B-band luminosity function of Schechter form with parameters from Driver et al. 2012. The ratio of observed to expected luminosity density at each pixel, clipped to the range zero to one, becomes the completeness fraction for that pixel at the reference distance. This is the anisotropic completeness map.

Beyond 100 Mpc, completeness degrades as a function of both distance and sky position. We model this degradation by computing, for each distance shell in steps of 50 Mpc out to 500 Mpc, the fraction of the expected luminosity function that is recovered per HEALPix pixel. The result is a two-dimensional completeness surface indexed by HEALPix pixel and distance shell. Every galaxy in the catalog is then assigned a completeness value by interpolating this surface at its pixel position and luminosity distance. This completeness value is stored as a floating point column on the galaxy table and will be treated as a mandatory input feature in every model from Phase 3 onward.

```mermaid
graph TD
    Raw[Raw GLADE+ Catalog z, RA, Dec, L_B] --> Ingest[PostgreSQL Ingestion]
    Ingest --> Indexed[(pgSphere spoint & HEALPix Indexing)]
    Indexed --> NSIDE64[Coarse HEALPix NSIDE 64 Binning]
    NSIDE64 --> ObservedDensity[Observed B-band Luminosity Density]
    Schechter[Schechter B-band Luminosity Function] --> ExpectedDensity[Expected Luminosity Density]
    ObservedDensity --> Ratio[Ratio: Observed / Expected]
    ExpectedDensity --> Ratio
    Ratio --> Mask[Completeness Fraction Surface per Pixel/Distance Shell]
    Mask --> AssignCompleteness[Interpolate & Save completeness_fraction on Galaxy Table]
```

The galactic plane presents a special case. The galactic latitude threshold below which extinction becomes severe is approximately 10 degrees in absolute value. Galaxies in this region carry an additional binary extinction flag. The completeness fraction in this region should be computed separately from the high-latitude population and treated with explicit uncertainty.

### Concrete Deliverables

A PostgreSQL database schema document specifying every table, column name, data type, unit, coordinate system, and index definition for the galaxy warehouse. A completeness computation pipeline design document specifying the luminosity function parameters used, the distance shell discretization, the pixel resolution, and the clipping and normalization conventions. A completeness mask output artifact stored as a HEALPix FITS file at NSIDE 64 containing the completeness fraction per pixel per distance shell. A data quality report documenting the distribution of completeness values across the sky, the fraction of the catalog with stellar mass estimates missing, the fraction with B-band luminosity missing, and the survey footprint coverage map. A galaxy warehouse validation report confirming that angular crossmatch queries against a test sky map return results in under one second, and that the HEALPix pixel index queries return correctly partitioned subsets.

### Risks & Mitigation Strategies

The luminosity function parameters used for completeness computation are themselves uncertain and survey-dependent. Mitigation: run the completeness computation with two independent parameter sets and compare the resulting masks. Where the two masks differ by more than 20 percent in completeness fraction, flag those pixels as high-uncertainty regions and propagate this flag as an additional binary node feature.

Stellar mass estimates in GLADE+ are missing for a significant fraction of entries, particularly those sourced from older catalogs. A model that uses stellar mass as a feature will have a biased training sample if missingness correlates with sky position or distance. Mitigation: for the completeness-corrected training pipeline, stellar mass must never be used as a raw feature. Instead, use the product of B-band luminosity and a fixed mass-to-light ratio as a proxy, which is available for nearly all entries with a measured luminosity.

The NSIDE 512 HEALPix index has approximately 3 million pixels covering the full sky. Building a database index on 22 million integer values is straightforward but the index build time at ingestion must be budgeted — this is a one-time cost of roughly 10 to 30 minutes on typical hardware and should not block pipeline testing.

---

## Phase 2: Live Alert Stream & 3D Spatial Cross-Matching

### Phase Objective

Build the alert ingestion pipeline that receives a LVK GW event notice from the GCN Kafka stream, parses the associated FITS sky map, extracts the 3D distance posterior, and executes a geometrically optimized spatial crossmatch against the galaxy warehouse to produce a candidate set of 10,000 to 50,000 galaxies within a strict latency budget of 60 seconds from alert receipt to candidate list delivery. This pipeline is the real-time critical path and must be entirely deterministic with no probabilistic or LLM components.

### Technical Architecture & Conceptual Data Flow

The GCN Kafka stream publishes VOEvent XML documents within minutes of a GW candidate detection. The ingestion service maintains a persistent Kafka consumer subscribed to the LVK alert topics. On receipt of a SIGNIFICANT alert — as opposed to an EARLYWARNING or RETRACTION — the pipeline begins immediately.

The FITS sky map is fetched from the URL embedded in the VOEvent. This is a multiresolution HEALPix FITS file in the LIGO.SKYMAP format, which encodes for each pixel the log probability density, the mean distance estimate, and the standard deviation of the distance estimate. The healpy library reads this file and provides the probability array indexed by HEALPix pixel number at the native resolution, typically NSIDE 512 or NSIDE 1024.

The first computational step is identifying the credible region pixels. We sort all sky map pixels by descending probability density and take the minimal set of pixels whose cumulative probability sums to 0.99. This is the 99 percent credible region. We then compute the 90 percent credible region the same way for reporting purposes. The pixel indices in the 99 percent region are the spatial filter for the galaxy crossmatch.

The 3D distance posterior per pixel is parameterized as a Gaussian mixture. For each pixel in the credible region, the sky map provides a mean distance and standard deviation in megaparsecs. We compute a per-pixel distance acceptance window as the mean distance plus or minus three standard deviations, clipped to physically meaningful bounds. Any galaxy whose luminosity distance falls outside this window for its containing pixel is excluded from the candidate set.

The crossmatch query proceeds in two stages to respect the latency budget. In the first stage, we query the galaxy warehouse using the HEALPix pixel index: select all galaxies whose NSIDE 512 pixel index is in the set of credible region pixels. This is a single integer membership query against a pre-built index and returns in under one second for any reasonable credible region size. The result is the set of galaxies spatially within the 99 percent credible region, typically numbering in the hundreds of thousands for a large localization but reducible by restricting to the 90 percent region if the count exceeds 100,000.

In the second stage, we apply the per-galaxy distance filter using the pixel-specific distance window. Each galaxy is assigned the distance parameters of its containing pixel and filtered against its luminosity distance. This reduces the candidate set to typically 10,000 to 50,000 galaxies for events at distances accessible to optical follow-up.

For each surviving candidate galaxy, we compute the initial feature vector: the sky map probability of the galaxy's pixel, the Gaussian likelihood of the galaxy's distance given the pixel's distance posterior, the galaxy's B-band luminosity, the galaxy's completeness fraction from the Phase 1 mask, the completeness flag for high-extinction regions, and the product of sky probability and distance likelihood as a combined localization score. These are the raw features that feed directly into Phase 3 baseline models with no additional transformation.

The candidate set with all features attached is written to a dedicated per-event database table and also serialized to a structured binary format for immediate consumption by the ranking engine.

```mermaid
graph TD
    Alert[GCN VOEvent] --> Fetch[Retrieve Sky Map FITS]
    Fetch --> PixelFilter[1. Extract 99% Credible Region Pixels]
    Fetch --> DistPosterior[2. Get per-pixel Distance Mean & Sigma]
    PixelFilter --> SpatialQuery[Stage 1: Spatial Query: SELECT where pixel_nside512 IN credible_region]
    Warehouse[(PostgreSQL Galaxy Table)] --> SpatialQuery
    SpatialQuery --> Candidates[Spatially Matched Galaxies]
    DistPosterior --> DistanceQuery[Stage 2: Distance Filter: absolute z_dist - mean <= 3 * sigma]
    Candidates --> DistanceQuery
    DistanceQuery --> FinalCandidates[Final Candidate Set: 10,000 - 50,000 galaxies]
```

### Concrete Deliverables

An alert ingestion service design document specifying the Kafka consumer configuration, the VOEvent parsing logic, the FITS retrieval mechanism, and the error handling for malformed or retracted alerts. A crossmatch pipeline design document specifying the two-stage query strategy, the pixel index resolution, the distance window computation formula, and the fallback behavior when the candidate set exceeds 50,000 galaxies. A latency profiling report documenting the measured wall-clock time for each pipeline stage on a representative O4 event, with explicit identification of the bottleneck stage. A per-event candidate table schema document specifying all output columns, units, and coordinate conventions. A retraction handling specification describing how the pipeline invalidates and cleans up candidate sets when LIGO issues a retraction notice.

### Risks & Mitigation Strategies

The primary latency risk is FITS file retrieval over the network. GW alerts during active observing runs can produce high concurrent traffic to the LIGO data servers. Mitigation: implement an exponential backoff retry with a maximum wait of 30 seconds, and maintain a local cache of the most recent 100 sky map files to handle reprocessing without re-fetching.

A critical correctness risk is HEALPix resolution mismatch. The sky map may be published at NSIDE 1024 while the galaxy index is built at NSIDE 512. Querying pixel membership at mismatched resolutions produces missed galaxies at region boundaries. Mitigation: all sky map pixels must be degraded to NSIDE 512 using healpy's ud_grade function with probability conservation before the crossmatch query, and this degradation step must be validated against a reference crossmatch on a known O3 event.

For events with very large localization areas exceeding 1000 square degrees, the 99 percent credible region at NSIDE 512 may contain more than 500,000 galaxies after the spatial filter and before the distance filter. The distance filter reduces this significantly but the intermediate memory allocation can be problematic. Mitigation: process the spatial query in pixel-batched chunks of 10,000 pixels at a time, applying the distance filter to each chunk before accumulating results.

---

## Phase 3: Immediate Tabular & Classical Baselines

### Phase Objective

Before any graph is constructed, establish two ranked baselines on the Phase 2 candidate sets and measure their performance on the simulation test set defined in Phase 0. The classical heuristic baseline must be implemented exactly as specified in Phase 0. The XGBoost baseline must be trained on engineered flat feature vectors and evaluated on the same events. The outcome of this phase determines whether the GNN hypothesis is worth pursuing at all.

### Technical Architecture & Conceptual Data Flow

The classical baseline requires no training. For each candidate galaxy in a test event's candidate set, the score is the product of three quantities: the GW sky map probability value at the galaxy's HEALPix pixel, the Gaussian probability density of the galaxy's distance given the pixel's distance posterior mean and standard deviation, and the galaxy's B-band luminosity converted to solar luminosities and normalized across the candidate set. Galaxies are ranked by this score in descending order and the evaluation metrics from Phase 0 are computed against the true host label.

The XGBoost baseline requires a training set, which at this phase must come from the simulation pipeline described conceptually in Phase 4. Since Phase 4 has not yet been built, we use the historical O3 and O4 events with known or plausible host associations as a small training set for initial validation. The full simulation-trained XGBoost is completed once Phase 4 delivers training data.

The feature vector for each galaxy candidate contains the following engineered quantities. The raw GW pixel probability. The distance likelihood score. The B-band luminosity. The stellar mass proxy computed as the product of B-band luminosity and a fixed mass-to-light ratio. The completeness fraction from the Phase 1 mask. The high-extinction binary flag. The ratio of the galaxy's distance to the event's distance posterior mode. The angular separation in arcminutes between the galaxy's position and the nearest pixel centroid in the 90 percent credible region. The log of the local galaxy number density computed within a projected radius of 1 Mpc from the candidate, derived by counting catalog neighbors. The interaction term between sky probability and distance likelihood, which encodes the joint localization quality. The ratio of the galaxy's luminosity to the total luminosity of all candidates within its HEALPix pixel, which encodes local luminosity dominance.

These features capture all the physical intuition encoded in the classical heuristic plus local environment context. The XGBoost model is trained with a pairwise ranking objective — specifically the LambdaRank formulation that directly optimizes a surrogate for MRR and HR@K — rather than a binary classification objective. This is critical: a model trained to classify host versus non-host will optimize for precision at the expense of ranking quality. A model trained with a ranking objective directly optimizes the metrics we care about.

Hyperparameter tuning proceeds with cross-validation at the event level, not the galaxy level. If ten events are available, cross-validation holds out one complete event at a time. Leaking galaxy-level samples from the same event across train and test folds would produce severely optimistic generalization estimates.

The outputs of this phase are two ranked lists per test event and a complete metrics report comparing classical heuristic versus XGBoost across HR@5, HR@10, MRR, and Median Rank.

### Concrete Deliverables

A baseline implementation specification document describing the exact formula for the classical heuristic score, the complete feature engineering logic for XGBoost, the training objective specification, the cross-validation strategy, and the hyperparameter search space. A baseline metrics report presenting the performance of both models on all Phase 0 metrics, stratified by localization area and distance. A feature importance analysis report showing which XGBoost input features contribute most to ranking quality. An explicit go or no-go recommendation on the GNN hypothesis based on the following criterion: if XGBoost does not improve HR@10 over the classical heuristic by at least five absolute percentage points, the assumption that learnable features beyond the classical three are present in this dataset is weakly supported and Phase 5 should be placed under formal review before proceeding.

### Risks & Mitigation Strategies

The most dangerous risk in this phase is event-level data leakage. If galaxy candidates from the same event appear in both train and test folds, the model will learn event-specific characteristics rather than generalizable ranking patterns. Every cross-validation split must be verified to contain zero shared event identifiers across the train and test partitions. This must be implemented as an explicit assertion in the validation infrastructure.

A second risk is that the completeness feature inadvertently encodes sky position in a way that correlates with the simulation's injection distribution. If synthetic events are injected preferentially in well-surveyed regions because host galaxies are better characterized there, the model may learn to rank well-surveyed regions highly for reasons unrelated to physical merit. Mitigation: stratify the training set by completeness decile and verify that model performance does not degrade uniformly in low-completeness regions.

---

## Phase 4: Robust Simulation & Distribution-Shift Stress Testing

### Phase Objective

Generate a synthetic BNS population large enough to train and evaluate the HGNN while explicitly building in distribution shift stress tests that measure model degradation when the underlying physical assumptions change. The simulation is not ground truth — it is a controlled environment for hypothesis testing. The evaluation infrastructure must treat it as such.

### Technical Architecture & Conceptual Data Flow

Binary neutron star merger simulations require two independent components. The first is a population synthesis model that generates the intrinsic BNS merger rate as a function of galaxy properties — specifically star formation history and stellar mass — and assigns each merger a delay time between binary formation and coalescence drawn from a probability distribution. The second is a gravitational wave detection model that applies the LIGO sensitivity function to determine which synthetic mergers would be detected, including the sky localization uncertainty as a function of detected signal-to-noise ratio and detector network geometry.

For population synthesis, the primary tool is COMPAS, which generates BNS populations under specified assumptions about mass distributions, natal kick velocities, and common envelope efficiency. The key parameters that represent physical uncertainty and must be varied for stress testing are: the delay time distribution power law index, the neutron star mass distribution mean and standard deviation, and the fraction of mergers occurring in early-type versus late-type host galaxies.

The simulation pipeline assigns each synthetic merger to a host galaxy drawn from the GLADE+ catalog, weighted by the galaxy's star formation rate proxy derived from B-band luminosity and a color-based morphological estimate. The merger is then assigned a sky position, a distance, and a GW sky map generated using BAYESTAR's fast localization algorithm given the event's signal-to-noise ratio in each detector and the O4 detector network sensitivity curve.

The critical evaluation design decision is the split structure. The simulation must produce three distinct datasets. The nominal training set uses the default COMPAS parameter values and spans the full GLADE+ sky. The in-distribution test set uses the same parameter values as training but contains events not seen during training. The out-of-distribution stress test set uses modified parameter values — specifically a shallower delay time distribution power law index, a higher fraction of early-type host galaxies, and a broader neutron star mass distribution — representing a universe where the population synthesis assumptions are wrong.

Every model trained in Phase 5 must be evaluated on all three splits. A model that achieves HR@10 of 60 percent on the in-distribution test set but drops to 35 percent on the out-of-distribution stress test set is a model that is memorizing the simulation's population assumptions rather than learning physically transferable ranking criteria. This degradation threshold — specifically a drop of more than 15 absolute percentage points between in-distribution and out-of-distribution HR@10 — is a formal failure criterion for the HGNN that must be defined before training begins.

### Concrete Deliverables

A simulation parameter document specifying all COMPAS configuration values for the nominal training population, the in-distribution test population, and each of three stress test populations covering delay time variation, host morphology variation, and mass distribution variation. A synthetic event catalog for each population stored in a standardized format with columns for event identifier, true host galaxy identifier, sky map file reference, distance, signal-to-noise ratio, and localization area. A simulation validation report confirming that the synthetic event population reproduces key observable statistics from the O3 and O4 catalogs: the distance distribution of detected events, the localization area distribution, and the ratio of BNS to NSBH event candidates. A stress test evaluation protocol document specifying the exact procedure for computing metrics on each split and the formal pass or fail criteria.

### Risks & Mitigation Strategies

The most dangerous risk is simulation overfitting propagating invisibly into the HGNN. If the stress test reveals large degradation and the response is to retune the simulation parameters to match the model's weaknesses, the stress test has been compromised. Mitigation: the stress test population parameters must be locked and version-controlled before any HGNN training begins. They are not adjusted based on model performance under any circumstances.

A structural risk is that the simulation assigns mergers to host galaxies using a weighting function that correlates with the completeness mask. Well-surveyed regions have better-characterized galaxy properties, which means the simulation preferentially places its injected hosts in well-characterized galaxies. The model then learns to rank well-characterized galaxies highly, which looks like good performance on the in-distribution test but reflects a data artifact. Mitigation: apply a de-weighting correction during training so that galaxies in high-completeness regions do not contribute disproportionately to the ranking loss.

---

## Phase 5: Spatial Heterogeneous Graph Neural Network

### Phase Objective

Design and train the HGNN that operates on the Galaxy-Tile bipartite graph and outputs a ranking score per galaxy candidate. The HGNN is permitted to proceed only if Phase 3 demonstrated that learnable signals exist beyond the classical heuristic. The architecture must be justified by specific physical hypotheses about what information the graph structure encodes that a flat feature vector does not.

### Technical Architecture & Conceptual Data Flow

The graph constructed for each GW event is a bipartite heterogeneous graph with two node types and one edge type. Galaxy nodes represent individual GLADE+ candidates within the credible volume. Tile nodes represent HEALPix pixels at NSIDE 64 resolution that contain at least one candidate galaxy. The graph contains no observatory nodes, no temporal nodes, and no external knowledge nodes. The scope is strictly spatial.

The physical motivation for the graph structure over a flat feature vector is specific and must be stated precisely. A flat feature vector treats each galaxy independently. The graph structure allows the model to learn that the ranking score of a galaxy is partially determined by the properties of the galaxies co-located within its tile. Specifically, if two galaxies share a high-probability tile and one has significantly higher mass, the relative ranking between them should reflect not just their individual properties but their competitive relationship within the tile's probability budget. This is a form of within-tile normalization that a flat model can approximate with the luminosity dominance feature engineered in Phase 3 but cannot generalize as flexibly.

Galaxy node features are: GW pixel probability, distance likelihood score, B-band luminosity, stellar mass proxy, completeness fraction, extinction flag, distance ratio, and luminosity dominance within tile. These are the same features used in the XGBoost baseline, enabling a controlled comparison where architectural differences rather than feature differences explain any performance gap.

Tile node features are: the total GW probability mass within the tile computed by summing pixel probabilities across the tile's constituent NSIDE 512 pixels, the number of candidate galaxies within the tile, the total B-band luminosity of all candidate galaxies in the tile, the mean completeness fraction of galaxies in the tile, and the tile's angular area in square degrees.

Edges connect each galaxy node to its containing tile node. Edge features are: the fraction of the tile's total luminosity contributed by this galaxy, and the angular offset in arcminutes between the galaxy's position and the tile centroid.

The message passing architecture uses the torch_geometric library's heterogeneous graph convolution framework. The forward pass performs two rounds of message passing. In the first round, galaxy nodes aggregate information from their tile node — specifically the tile's total probability mass and galaxy count — which gives each galaxy context about how competitive its local region is. In the second round, tile nodes aggregate information from their member galaxy nodes — specifically a luminosity-weighted mean of galaxy features — which updates the tile representation to reflect its candidate population. After two rounds, each galaxy node's representation is passed through a two-layer multilayer perceptron that outputs a scalar ranking score.

The training objective is a listwise ranking loss. For each simulated event, the model receives the full candidate set as a graph and produces scores for all galaxy nodes simultaneously. The loss function penalizes rankings where the true host galaxy receives a lower score than non-host galaxies, weighted by the reciprocal of the rank position — this is the LambdaRank formulation adapted for graph-structured outputs. The weighting ensures that errors near the top of the ranking are penalized more severely than errors deep in the list.

```mermaid
graph LR
    subgraph Tile Node
        Tile[Tile Node: NSIDE 64 Pixel<br>- Total Prob Mass<br>- Candidate Count<br>- Total Luminosity]
    end
    subgraph Galaxy Nodes
        Gal1[Galaxy 1 Node<br>- z, RA, Dec<br>- Completeness<br>- Luminosity]
        Gal2[Galaxy 2 Node<br>- z, RA, Dec<br>- Completeness<br>- Luminosity]
    end
  
    Gal1 -- Edge: Lum Frac & Angular Offset --> Tile
    Gal2 -- Edge: Lum Frac & Angular Offset --> Tile
  
    %% Message passing path
    Tile -. Round 1 Msg Passing: Co-location Context .-> Gal1
    Tile -. Round 1 Msg Passing: Co-location Context .-> Gal2
  
    Gal1 -. Round 2 Msg Passing: Competitor Update .-> Tile
    Gal2 -. Round 2 Msg Passing: Competitor Update .-> Tile
```

### Concrete Deliverables

An HGNN architecture specification document describing every node type, edge type, feature vector, message passing operation, and output layer with explicit dimensionality annotations. A training configuration document specifying the optimizer, learning rate schedule, batch size measured in events rather than galaxies, regularization strategy, and early stopping criterion. A model comparison report presenting HGNN performance against XGBoost and classical baselines on the in-distribution test set and all three out-of-distribution stress test sets. An ablation study report measuring the performance impact of removing each architectural component: tile nodes only, galaxy nodes only, two rounds of message passing versus one, and edge features versus no edge features. A formal architectural decision document stating whether the HGNN passes or fails the Phase 0 success criteria and providing a recommendation for Phase 6 integration.

### Risks & Mitigation Strategies

The primary technical risk is graph construction latency at inference time. For a live alert with 30,000 candidate galaxies and 500 tile nodes, constructing the torch_geometric heterogeneous graph data object and running the forward pass must complete in under 30 seconds to remain within the overall 60-second latency budget. Mitigation: pre-compute and cache tile node features as soon as the candidate set is finalized in Phase 2. The HGNN forward pass then only requires loading the pre-cached tile features and constructing the edge index, which is a single integer lookup per galaxy.

A representational risk is that the HGNN degenerates into learning the same features as XGBoost because the tile-level aggregation simply reconstructs the luminosity dominance feature. Mitigation: the ablation study must include a graph with no tile nodes — pure galaxy nodes with no message passing — as a baseline. If this degenerate graph matches HGNN performance, the message passing is not contributing and the architecture has failed its purpose.

---

## Phase 6: Deterministic Scheduling & Operational Post-Processing

### Phase Objective

Consume the HGNN's ranked galaxy list and convert it into a concrete, constraint-satisfying observation sequence for one or more telescopes using entirely deterministic scheduling logic. No probabilistic models, no language models, and no learned components participate in this phase. The output is a timed observation plan that can be executed directly by a telescope control system.

### Technical Architecture & Conceptual Data Flow

The HGNN outputs a ranked list of galaxy candidates with scores. This list is the input to the scheduling layer. The scheduling layer's job is to select which galaxies to observe, in what order, given the finite time available before key candidates set below the horizon or the kilonova fades past detection threshold.

The scheduling layer operates in four sequential deterministic steps.

The first step is observability filtering. Using astropy's coordinate transformation framework and the observatory's geographic coordinates, the scheduler computes for each candidate galaxy the altitude as a function of time over the next six hours. Any galaxy whose altitude falls below 25 degrees at all times in the observation window is removed from the candidate set. Any galaxy whose angular separation from the moon is less than 30 degrees is flagged but not automatically removed — moon proximity thresholds are observatory-specific and are read from a configuration file. The airmass at the scheduled observation time is computed as the secant of the zenith angle and stored as a scheduling quality factor.

The second step is slew cost computation. Given an initial telescope pointing position — either the previous observation target or a default park position — the angular separation to each remaining candidate is computed using astropy's separation method. This angular distance is converted to a slew time estimate using a telescope-specific slew rate parameter, typically expressed in degrees per second, read from the observatory configuration. Total slew time plus minimum exposure time plus readout time gives the time cost per observation.

The third step is linear program formulation. The scheduling problem is formulated as a binary integer program. Decision variables are binary indicators for whether each candidate galaxy is included in the observation sequence and at what time slot it is scheduled. The objective function maximizes the total HGNN ranking score of observed galaxies, weighted by the kilonova detectability factor at the scheduled observation time, which is a deterministic function of the expected light curve evolution derived from the Kasen et al. kilonova model grid interpolated at the event's estimated distance and time since merger. Constraints enforce the telescope's time budget, the requirement that each galaxy is scheduled at most once, the precedence constraint that the telescope must physically slew between consecutive observations within the allocated time, and the observability constraint that each scheduled galaxy must have altitude above 25 degrees at its scheduled time.

The linear program is solved using the scipy linear programming solver or the open-source HiGHS solver, both of which produce exact optimal solutions for problems of this size — typically 50 to 200 candidates — in under one second.

The fourth step is output formatting. The solver output is converted to a time-ordered observation table containing for each scheduled observation: the galaxy identifier, right ascension, declination, scheduled start time in UTC, expected airmass at observation time, estimated slew time from previous target, HGNN rank score, and recommended exposure time computed from the expected kilonova brightness at the event distance and the observatory's instrument sensitivity.

```mermaid
graph TD
    Candidates[HGNN Ranked Candidates] --> Step1[Step 1: Observability Filtering<br>- Altitude > 25 degrees?<br>- Moon distance > 30 degrees?]
    Step1 --> Step2[Step 2: Slew Cost Computation<br>- Angular distance to previous target<br>- Slew time = distance / slew rate]
    Step2 --> Step3[Step 3: Binary Integer Program BIP<br>- Maximize HGNN score * Kasen light curve weight<br>- Subject to: time, slew, & observability limits]
    Step3 --> Step4[Step 4: Output Generation<br>- Time-ordered sequence table<br>- Scheduled start times & recommended exposures]
```

### Concrete Deliverables

A scheduling pipeline design document specifying the observability filter parameters, the slew model formulation, the linear program objective and all constraint types, the solver choice and its latency profile on representative problem sizes, and the output table schema. An observatory configuration file schema document specifying all parameters that must be set per observatory including geographic coordinates, slew rate, instrument field of view, minimum altitude, readout time, and moon avoidance angle. A scheduling validation report demonstrating that the scheduler produces feasible observation sequences — meaning all scheduled targets are above the altitude limit at their scheduled times and all slew times are physically achievable — for five representative O4 events with three different observatory configurations.

### Risks & Mitigation Strategies

The linear program can become infeasible if the observation window is too short or too many constraints are active simultaneously. Mitigation: implement a constraint relaxation cascade — first relax the moon avoidance to 20 degrees, then to 15 degrees, then remove it entirely — until a feasible solution is found. Log each relaxation step so observers know what was compromised.

A correctness risk is that the kilonova detectability weighting in the objective function uses an incorrect time-since-merger estimate. The merger time is estimated from the GW signal but carries uncertainty. Mitigation: compute detectability weights at three time-since-merger values spanning the credible interval and use the minimum detectability across the three as a conservative weight.

---

## Phase 7: FastAPI Core & Asynchronous LangGraph Agents

### Phase Objective

Expose the Phase 2 through Phase 6 pipeline as a low-latency REST API for programmatic alert consumption, and build an asynchronous LangGraph agent network that operates entirely off the critical real-time path for post-event reporting, literature contextualisation, and retrospective performance logging. The LangGraph layer never touches alert routing, scheduling, or inference.

### Technical Architecture & Conceptual Data Flow

The FastAPI service exposes three primary endpoints. The alert intake endpoint receives a GW event identifier, fetches or accepts the sky map, triggers the Phase 2 crossmatch pipeline, and immediately returns a job identifier with an estimated completion time. The status endpoint allows polling for job completion. The results endpoint returns the complete ranked galaxy list with all features, the HGNN scores, and the deterministic observation schedule in a structured format. The entire synchronous path from alert receipt to results delivery must complete within 60 seconds for events with localization areas below 500 square degrees.

Error handling on the synchronous path must be comprehensive and explicit. If the FITS file is unavailable, the system falls back to a sky map constructed from the alert's parameter estimates using a Gaussian approximation. If the HGNN inference fails, the system automatically falls back to the XGBoost baseline. If the XGBoost baseline fails, the system falls back to the classical heuristic. Each fallback is logged with a severity level and the response payload includes a metadata field indicating which model tier produced the result.

The LangGraph asynchronous network is triggered after the synchronous path completes and operates on a separate worker process with no connection to the real-time execution path. It consists of four nodes.

The literature contextualization node receives the event parameters — distance, localization area, source classification probabilities — and performs a RAG query against a vector database containing indexed abstracts and key findings from the arXiv astro-ph.HE and astro-ph.CO corpora, filtered to papers published after 2017. The query retrieves the five most similar historical events based on an embedding of the event parameter vector, and the LLM synthesizes a two-paragraph context summary describing what the historical analogues looked like and what EM counterpart was or was not found.

The performance logging node retrieves the ranked output from the current event, formats it with all metadata, and writes a structured performance record to the retrospective database. This record includes the event parameters, the model tier used, the top 20 ranked galaxies with all features and scores, and the observation schedule.

The retrospective analysis node runs 72 hours after the event, queries any GCN circulars or Astronomer's Telegrams filed for this event identifier using the astroquery GCN interface, extracts any reported counterpart positions, and checks whether the reported position falls within a GLADE+ galaxy in the top 20 ranked candidates. The result — a binary hit or miss at each rank threshold — is appended to the performance record and used to update the in-production calibration statistics.

The report generation node takes the literature context, the ranked output, the observation schedule, and any retrospective results, and passes them to the LLM with a structured prompt requesting a natural language event summary in the style of a GCN circular draft. This draft is stored in the database and optionally surfaced through a review interface. It is never sent to any external system without human review.

### Concrete Deliverables

A FastAPI service design document specifying all endpoints, request and response schemas, timeout budgets per pipeline stage, fallback cascade logic, and error response formats. A LangGraph agent topology document specifying each node's trigger condition, input data contract, LLM prompt template structure, output data contract, and failure handling behavior. A vector database configuration document specifying the embedding model used for arXiv abstract indexing, the index update frequency, and the similarity metric. A retrospective analysis pipeline design document specifying the GCN query strategy, the counterpart matching logic, and the performance database schema. An integration test specification covering the full synchronous path from alert receipt to observation schedule delivery for three representative events, including one retraction scenario and one fallback-to-classical-heuristic scenario.

### Risks & Mitigation Strategies

The LangGraph report generation node uses an LLM that can produce scientifically incorrect statements with high confidence. The mitigations are structural rather than probabilistic: all numerical values in the generated report are injected as template variables from the structured pipeline outputs rather than generated by the LLM from memory, the LLM is instructed only to generate connecting prose and interpretive language rather than numerical claims, and the report is watermarked in its metadata as AI-drafted and requires explicit human approval before any external distribution.

The retrospective analysis node depends on timely GCN circular publication, which is not guaranteed. Mitigation: the node is designed to run multiple times with exponential backoff over 72 hours rather than once, and it records a no-counterpart-found result only after seven days have passed without a matching report, which is consistent with the typical timescale of follow-up campaign completion reporting.

---

## Cross-Phase Architectural Invariants

Three constraints apply to every phase without exception and must be enforced through code review and documentation review at the completion of each phase.

The completeness feature is mandatory in every model. No model — classical baseline, XGBoost, or HGNN — is permitted to produce rankings without the completeness fraction as an input. Any experiment that omits this feature must be explicitly labeled as a completeness-ablation experiment and must not be used as a primary result.

The critical real-time path contains zero LLM calls. The synchronous pipeline from alert receipt to observation schedule delivery is implemented entirely with deterministic, numerically stable computations. Any proposed change to the synchronous path that introduces a probabilistic component requires a formal architectural review with an explicit latency and reliability justification.

Event-level cross-validation is enforced everywhere. No evaluation metric reported in any phase may be computed using a train-test split that shares event identifiers across partitions. This invariant is verified by an automated assertion in the evaluation infrastructure that must pass before any metrics report is accepted.
