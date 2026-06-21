# GravLens-MMA: Metrics Specification

## Purpose

This document locks the precise mathematical definition, computation procedure, test set requirements, and reporting format for every evaluation metric used in GravLens-MMA. It is written before any model sees training data. Metric definitions here take precedence over any implementation detail. If an implementation produces a metric value that cannot be derived from the definitions here, the implementation is wrong.

---

## Evaluation Unit

The unit of evaluation is one GW event. All metrics are computed per event and then aggregated across events. Galaxy-level aggregation is never used as a primary metric because it conflates events with large candidate sets, which have more non-host galaxies and therefore appear to have better precision at the expense of recall on the true host.

```mermaid
graph TD
    Alert[GW Event Alert] --> Model[Model Prediction]
    Model --> Ranking[Rank Candidate Galaxies]
    Ranking --> GetRank[Find Rank of True Host]
    GetRank --> Metric1[HR@K: Host Rank <= K?]
    GetRank --> Metric2[MRR: 1 / Host Rank]
    GetRank --> Metric3[Median Rank: Median of Host Ranks]
    Ranking --> SumProb[Sum GW Probabilities of Top N]
    SumProb --> Metric4[OBR@N: Sum Top N Probabilities / Total Candidates Probabilities]
```

---

## Test Set Requirements

The test set used for all primary metric reporting must satisfy the following conditions simultaneously.

Every event in the test set must have exactly one true host galaxy label. For simulation events this is the injected host. For real events this requires a confirmed positional match between a reported optical counterpart and a GLADE+ galaxy within 30 arcseconds.

The true host galaxy must be present in the GLADE+ catalog and must have passed the Phase 2 spatial and distance crossmatch filters for that event. Events where the true host is not in the candidate set are excluded from all metric computations and the exclusion fraction is reported separately.

No event in the test set may share any calendar month with any event in the training set. This temporal split prevents the model from learning event-specific sky map characteristics that may correlate between events occurring in similar parts of the sky during the same observing period.

The test set must contain a minimum of 50 events to produce meaningful bootstrap standard errors on HR@10. If the real-event test set is smaller, simulation events from the in-distribution test population are used as the primary evaluation dataset with real events reported as a secondary validation.

---

## Metric Definitions

### HR@K — Hit Rate at K

Mathematical definition: HR@K equals the sum over all N test events of the indicator function I(rank of true host in event e is less than or equal to K), divided by N.

$$
\text{HR@K} = \frac{1}{N} \sum_{e=1}^{N} \mathbb{I}(\text{rank}(h_e, e) \le K)
$$

where $h_e$ is the true host galaxy of event $e$, and $\text{rank}(h_e, e)$ is its 1-indexed rank in the model's sorted list for that event.

Required K values: 5 and 10. Both must be reported for every model comparison.

Computation procedure: for each test event, retrieve the ranked candidate list produced by the model under evaluation. Identify the position of the true host galaxy in this list by matching on galaxy_id. If the true host appears at position K or earlier in the list, the event contributes 1 to the numerator. If the true host appears after position K or is absent from the ranked list despite being in the candidate set, the event contributes 0.

Reporting format: reported as a percentage with two decimal places and a bootstrap standard error computed from 10,000 bootstrap samples over the test event set.

Stratification: reported separately for three localization area strata defined by localization_area_a95_deg2:

- Well-localized: A95 < 200 square degrees
- Moderately localized: 200 <= A95 <= 800 square degrees
- Poorly localized: A95 > 800 square degrees

### MRR — Mean Reciprocal Rank

Mathematical definition: MRR is the mean of the reciprocal ranks of the true host galaxies across all test events.

$$
\text{MRR} = \frac{1}{N} \sum_{e=1}^{N} \frac{1}{\text{rank}(h_e, e)}
$$

If the true host galaxy $h_e$ is not present in the candidate set or ranked list, its reciprocal rank is defined as 0.

Computation procedure: For each test event, locate the true host galaxy in the ranked candidate list and record its rank $r_e$. Compute the reciprocal rank $1/r_e$. If the true host is missing, the reciprocal rank is 0. Average these values across the $N$ events in the test set.

Reporting format: reported as a float between 0.000 and 1.000 with three decimal places and a bootstrap standard error computed from 10,000 bootstrap samples.

Stratification: reported separately for the A95 strata defined above.

### Median Rank

Mathematical definition: Median Rank is the median value of the ranks of the true host galaxies across all test events.

$$
\text{Median Rank} = \text{median} \left( \{ \text{rank}(h_e, e) \}_{e=1}^{N} \right)
$$

If the true host is missing from the candidate set, it is assigned a rank of infinity (or $C_e + 1$, where $C_e$ is the candidate set size for event $e$) for the purpose of the median computation.

Computation procedure: Find the rank of the true host galaxy for each event. Sort the ranks of the $N$ events and find the middle value. If $N$ is even, compute the average of the two middle values.

Reporting format: reported as an integer (or float with one decimal place if $N$ is even) with a bootstrap standard error.

Stratification: reported separately for the A95 strata.

### OBR@N — Observation Budget Recovery at N

Mathematical definition: OBR@N is the fraction of total gravitational wave probability mass contained within the top N ranked galaxies relative to the total probability mass of all candidates.

$$
\text{OBR@N} = \frac{\sum_{i=1}^{N} P_{\text{GW}}(g_{i,e})}{\sum_{g \in \mathcal{C}_e} P_{\text{GW}}(g)}
$$

where $g_{i,e}$ is the galaxy at rank $i$ in event $e$, $P_{\text{GW}}(g)$ is the raw GW pixel probability for galaxy $g$, and $\mathcal{C}_e$ is the full candidate set for event $e$.

Required N values: 10, 20, and 50.

Computation procedure: For each test event, sort the candidate set by the model's score in descending order. Take the top $N$ galaxies. Sum their raw pixel probabilities from the sky map. Divide this by the sum of raw pixel probabilities of all candidate galaxies in the event's candidate set. Average this ratio across all events in the test set.

Reporting format: reported as a percentage with two decimal places and a bootstrap standard error computed from 10,000 bootstrap samples.

Stratification: reported separately for the A95 strata.

---

## Model Evaluation Gates and Decision Criteria

### Phase 3 Gate: XGBoost vs Classical Heuristic

- **Threshold**: XGBoost must achieve an improvement of at least **5.00 absolute percentage points** in HR@10 over the classical heuristic baseline on the held-out simulation test set.
- **Fail Condition**: If the threshold is not met, the GNN hypothesis is considered weakly motivated. Development of the HGNN (Phase 5) is placed under formal review with a recommendation to pivot to advanced tabular feature engineering.

### Phase 5 Gate: HGNN vs XGBoost

- **Threshold**: HGNN must achieve an improvement of at least **5.00 absolute percentage points** in HR@10 over the XGBoost baseline on the in-distribution simulation test set.
- **Fail Condition**: If the threshold is not met, the HGNN is not promoted to the operational pipeline. The XGBoost model becomes the production ranking model.

### Phase 5 Stress Test Gate: Distribution Shift Robustness

- **Threshold**: HGNN performance (HR@10) must not degrade by more than **15.00 absolute percentage points** when evaluated on any of the out-of-distribution stress test populations relative to its performance on the in-distribution test set.
- **Fail Condition**: If degradation exceeds 15.00 percentage points on any single stress test population, the model is flagged as fragile and its operational deployment is suspended until the instability is resolved.
