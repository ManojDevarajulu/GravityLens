# GravLens-MMA: Research Design & Problem Specification

## Problem Statement

When the LIGO-Virgo-KAGRA detector network detects a gravitational wave event, it publishes a public alert within minutes containing a sky localization map encoded as a HEALPix probability distribution. For binary neutron star merger events — the only class of GW source confirmed to produce detectable optical counterparts — the localization region typically spans hundreds to thousands of square degrees. The optical counterpart, a kilonova produced by the radioactive decay of heavy elements synthesized in the merger ejecta, peaks in brightness within hours and fades below detection threshold within one to three days. Telescope teams worldwide must therefore decide, within minutes of receiving the alert, which galaxies or sky regions to observe first using finite telescope time and finite instrument sensitivity.

The current decision-making process is partially automated through tools like gwemopt and m4opt, which implement heuristic ranking strategies based on GW sky map probability and galaxy catalog crossmatching. These tools are deterministic, fast, and well-validated for their intended use. However, they treat each galaxy candidate independently, applying a fixed mathematical formula that does not adapt to the spatial structure of the candidate population, does not account for catalog incompleteness in a principled way, and does not learn from the outcomes of previous follow-up campaigns. As the LIGO detector network improves sensitivity and the event rate increases — with O5 expected to detect multiple BNS candidates per month — the gap between available follow-up resources and the volume of actionable alerts will widen. A system that ranks candidates more accurately, even by a modest margin, has direct scientific value: a higher-ranked true host means a higher probability of catching the kilonova in the first observation rather than the third, which determines whether spectroscopic follow-up is possible before the transient fades.

GravLens-MMA is a research platform that investigates whether a heterogeneous graph neural network operating on the spatial structure of galaxy candidates within a GW localization volume can rank the true host galaxy more accurately than existing heuristic and flat-feature machine learning approaches, and whether that improvement is robust to realistic catalog incompleteness and astrophysical population uncertainty.

---

## Research Hypothesis

A heterogeneous graph neural network operating on a bipartite galaxy-tile graph, where galaxy nodes carry per-object features and tile nodes carry aggregate localization features, will rank the true host galaxy within the top ten candidates more frequently than an optimized XGBoost model trained on the same per-galaxy flat feature vector, as measured by HR@10 on a held-out simulation test set drawn from the same population distribution as training data, and will not degrade by more than fifteen absolute percentage points on HR@10 when evaluated on out-of-distribution stress test populations with modified astrophysical parameters.

---

## Baseline Formulation

> [!IMPORTANT]
> The distance term below is superseded by **Design Amendment A1**.

The classical heuristic baseline is the mathematical floor against which all models are measured. It assigns each candidate galaxy a score computed as the product of three terms.

The first term is the gravitational wave pixel probability. For each candidate galaxy, we identify the HEALPix pixel at resolution NSIDE 512 that contains the galaxy's sky position. The GW sky map assigns a probability density value to each pixel representing the posterior probability that the GW source lies within that pixel's solid angle. This value is read directly from the sky map FITS file's probability array and requires no transformation beyond normalization to verify that the full-sky probabilities sum to one.

The second term is the distance likelihood. The GW sky map provides, for each HEALPix pixel, a mean distance estimate in megaparsecs and a standard deviation in megaparsecs derived from the BAYESTAR localization posterior. For each candidate galaxy whose luminosity distance is known from its redshift and a fixed cosmology using H0 equal to 67.4 kilometers per second per megaparsec and flat LCDM with matter density 0.315, we evaluate the Gaussian probability density function at the galaxy's distance given the pixel's distance mean and standard deviation. This produces a per-galaxy distance compatibility score that is high when the galaxy lies near the GW distance estimate and low when it lies in the foreground or background.

The third term is the galaxy prior. This is the B-band luminosity of the galaxy expressed in units of solar B-band luminosity, where the solar absolute B-band magnitude is taken as 5.36. The B-band luminosity serves as a proxy for the stellar mass of the galaxy and therefore for the expected rate of binary neutron star mergers it hosts under population synthesis assumptions. This term is normalized across the candidate set by dividing each galaxy's luminosity by the sum of luminosities across all candidates in the event's credible volume, producing a relative prior weight between zero and one.

The classical score for galaxy i in event e is therefore:

Score(i, e) = P_GW(pixel containing i) multiplied by GaussianPDF(distance of i, mean distance of pixel, sigma distance of pixel) multiplied by NormalizedLuminosity(i, e)

```mermaid
graph TD
    Map[GW Sky Map FITS] -->|Pixel Lookup| PGW[P_GW: Pixel Probability]
    Map -->|Pixel Distance Posterior| Dist[Gaussian PDF: Distance Likelihood]
    Catalog[Galaxy Catalog GLADE+] -->|Redshift / Cosmology| GalaxyDist[Galaxy Distance]
    GalaxyDist --> Dist
    Catalog -->|B-band Luminosity| Prior[Normalized Luminosity Prior]
    PGW -->|Multiply| Score[Classical Heuristic Score]
    Dist -->|Multiply| Score
    Prior -->|Multiply| Score
```

Candidates are ranked by this score in descending order. The classical baseline requires no training data, no model fitting, and no learned parameters. It is computed identically for every event using only the sky map and the galaxy catalog. This is the implementation validated in gwemopt and described in Singer et al. 2016.

---

## Feature Engineering Specification

The following features are used in all models beyond the classical baseline. Every feature listed here must appear in the data dictionary. No model may use a feature not listed here without a formal addition to this document.

The raw GW pixel probability is the BAYESTAR sky map probability density at the galaxy's NSIDE 512 pixel, read directly from the sky map FITS file without transformation.

The distance likelihood score is the Gaussian probability density evaluated at the galaxy's luminosity distance given the pixel's distance posterior mean and standard deviation, as defined in the baseline formulation above.

The B-band luminosity is the galaxy's absolute B-band luminosity in solar units, sourced from the GLADE+ catalog field L_B.

The stellar mass proxy is the product of B-band luminosity and a fixed mass-to-light ratio of 1.4 solar masses per solar luminosity in B-band, following Bell et al. 2003. This proxy is used instead of the GLADE+ stellar mass estimate because the stellar mass field is missing for a significant fraction of catalog entries, while B-band luminosity is available for nearly all entries with a measured redshift.

The completeness fraction is the survey completeness value at the galaxy's sky position and luminosity distance, derived from the anisotropic completeness mask computed in Phase 1. It is a float between zero and one, where one indicates full expected luminosity density recovery and values below 0.5 indicate regions where fewer than half of the expected galaxies at that distance are present in the catalog.

The extinction flag is a binary integer equal to one if the galaxy's galactic latitude is below ten degrees in absolute value, indicating potential dust extinction affecting photometric measurements and catalog completeness, and zero otherwise.

The distance ratio is the galaxy's luminosity distance divided by the mode of the event's full sky distance posterior, providing a normalized measure of how close the galaxy is to the most probable merger distance relative to the event's overall distance scale.

The angular separation to credible region boundary is the angular distance in arcminutes between the galaxy's sky position and the nearest pixel boundary of the 90 percent credible region. Galaxies near the boundary of the credible region have different ranking behavior than galaxies near the probability peak and this feature allows models to learn that distinction.

The local galaxy number density is the count of other GLADE+ catalog galaxies within a projected angular radius corresponding to one megaparsec at the event's most probable distance, divided by the area of that circle in square megaparsecs. This feature captures the local large-scale structure environment of each candidate.

The luminosity dominance within tile is the galaxy's B-band luminosity divided by the sum of B-band luminosities of all candidate galaxies within the same NSIDE 64 tile. This feature quantifies how much of the tile's total luminosity is concentrated in this galaxy. A galaxy that contains 80 percent of a tile's total luminosity is treated differently by a physically motivated model than a galaxy in a tile where luminosity is distributed uniformly across many objects.

The joint localization score is the product of the raw GW pixel probability and the distance likelihood score. This interaction term is included explicitly because it captures the joint quality of the sky-plane and line-of-sight localization for this galaxy and is the dominant term in the classical heuristic.

> [!NOTE]
> **Future Feature Extensions:** Future versions of this framework may incorporate galaxy morphology, color, star formation proxies, or catalog-derived stellar mass estimates as model inputs, once selection bias and completeness effects are formally understood.

---

## Design Amendment A1: Distance Term as Volume Probability Density (2026-11-30)

**Supersedes** the distance likelihood in the Baseline Formulation and Feature Engineering sections above. Approved by the project owner during review of Phase 2, before any model was trained or any metric computed.

**New definition.** For a galaxy at catalog distance $d$ with distance error $\sigma_{gal}$, in a sky map pixel with `DISTMU` $\mu$, `DISTSIGMA` $\sigma$ and `DISTNORM` $\hat N$:

$$\text{distance\_likelihood\_score} = \hat N \cdot \mathcal{N}(d \mid \mu, \sigma_{eff}), \qquad \sigma_{eff} = \max\left(\sqrt{\sigma^2 + \sigma_{gal}^2},\ 1\ \text{Mpc}\right)$$

Multiplied by the pixel probability (NSIDE 512 pixels share one solid angle), this is proportional to the posterior probability per unit volume at the galaxy. The classical score is `gw_pixel_probability x distance_likelihood_score x normalized B-band luminosity`.

- $\sigma_{gal}$ is the catalog distance error when positive; otherwise 5% of $d$ for photometric redshifts and 0.5% otherwise.
- Pixels are invalid, and their galaxies excluded, unless $\mu$ is finite, $\sigma > 0$ and $\hat N > 0$. $\mu$ may be negative.
- Candidates lie within $3\sigma_{eff}$ of $\mu$. When more than 50,000 match, those with the highest classical score are kept, galaxies without luminosity rank last, and the matched count and credible level are stored on the event.

**Justification.** The plain Gaussian omits $\hat N$, which differs between pixels, so scores are not comparable across the sky. Singer et al. (2016, supplement arXiv:1605.04242) define the distance density as $p(r \mid \hat n) = \hat N\,\mathcal{N}(r \mid \mu, \sigma)\,r^2$ and rank galaxies by probability per unit volume, in which the $r^2$ cancels. Adding $\sigma_{gal}$ in quadrature is this project's extension: it marginalizes the Gaussian term over a Gaussian galaxy distance error with a flat distance prior.

---

## Evaluation Metrics

All metrics are computed at the event level. The unit of evaluation is one GW event with one true host galaxy label. All metrics are reported as means across the test set with standard errors computed by bootstrapping over events.

### Hit Rate at K

HR@K is the fraction of test events for which the true host galaxy appears at rank K or better in the model's ranked output. Formally, for a test set of N events, HR@K equals one divided by N multiplied by the sum over all events of the indicator function that equals one if the rank of the true host in that event is less than or equal to K and zero otherwise.

For this project, K equals 5 and K equals 10 are the primary evaluation targets. HR@5 represents a strict budget of five observations. HR@10 represents a more typical realistic observation budget for a follow-up campaign during the first night after a GW alert.

An HR@10 of 0.50 means that in half of all test events, the true host galaxy is ranked within the first ten candidates. An HR@10 of 0.70 means that in 70 percent of events, an observer following the model's ranked list would observe the true host within the first ten pointings.

### Mean Reciprocal Rank

MRR is the mean over all test events of the reciprocal of the rank position of the true host galaxy. Formally, MRR equals one divided by N multiplied by the sum over all events of one divided by the rank of the true host in that event.

A true host ranked first contributes 1.0 to the sum. A true host ranked second contributes 0.5. A true host ranked fifth contributes 0.2. A true host ranked fiftieth contributes 0.02. MRR is sensitive to how high in the list the correct answer appears across all events, not just whether it appears within a fixed cutoff.

MRR is the primary metric for comparing models where both achieve similar HR@10 but differ in how consistently they place the true host near the top of the list.

### Median Rank

Median Rank is the median value of the rank of the true host galaxy across all test events. Unlike MRR, Median Rank is robust to outlier events where the true host is ranked extremely poorly due to catalog incompleteness or unusual event geometry. A model with MRR of 0.15 and Median Rank of 4 is qualitatively different from a model with MRR of 0.15 and Median Rank of 12, and this distinction matters for operational planning.

### A95 as Evaluation Covariate

A95 is the sky area in square degrees of the 95th percentile GW localization region. It is not a model performance metric. It is a covariate used to stratify all metric reports. All metrics are reported separately for three strata: well-localized events with A95 below 200 square degrees, moderately localized events with A95 between 200 and 800 square degrees, and poorly localized events with A95 above 800 square degrees. The ranking problem is fundamentally different in difficulty across these strata and a model that performs well only on well-localized events is not a general solution.

### Observation Budget Recovery

Observation Budget Recovery measures what fraction of the total probability mass within the 3D credible volume is covered by the galaxies in the top N ranked positions. Formally, for a ranked list of candidates ordered by model score, and for a budget of N observations, OBR@N is the sum of the GW probability weights of the top N galaxies divided by the sum of GW probability weights of all candidates in the credible volume.

OBR@N is most relevant for events where the true host is unknown, which is the majority of real-world cases. A model with OBR@20 of 0.35 covers 35 percent of the credible volume probability mass with only 20 observations, which directly measures how efficiently the model concentrates the observation budget on the most probable sky regions.

For this project, OBR is computed at N equal to 10, 20, and 50.

---

## Success and Failure Criteria

These criteria are locked at Phase 0 and do not change based on experimental outcomes. Any proposal to revise these criteria must be documented as a formal design change with a written justification.

```mermaid
graph TD
    Start[Nominal Simulation Population] --> Train[Train Models]
    Train --> Gate1{Phase 3 Gate:<br>XGBoost vs Heuristic}
    Gate1 -->|XGBoost HR@10 - Heuristic HR@10 >= 5%| ProceedGNN[Proceed to Phase 5 HGNN]
    Gate1 -->|< 5%| ReviewGNN[Formal GNN Review / Pivot]
    ProceedGNN --> TrainGNN[Train HGNN]
    TrainGNN --> Gate2{Phase 5 Gate:<br>HGNN vs XGBoost}
    Gate2 -->|HGNN HR@10 - XGBoost HR@10 >= 5%| StressTest[Run OOD Stress Tests]
    Gate2 -->|< 5%| DeployXGB[Deploy XGBoost to Production]
    StressTest --> Gate3{Phase 5 Stress Test Gate:<br>OOD Robustness}
    Gate3 -->|Degradation <= 15%| DeployHGNN[Deploy HGNN to Production]
    Gate3 -->|> 15%| Fragile[Flag HGNN as Fragile / Refine]
```

### Phase 3 Gate: XGBoost vs Classical Heuristic

If the XGBoost model trained on the full Phase 3 feature vector does not achieve an improvement of at least five absolute percentage points over the classical heuristic baseline on HR@10 on the in-distribution simulation test set, the assumption that learnable features beyond the classical three terms are present in this dataset at useful signal strength is not supported. In this case, Phase 5 HGNN development is placed under formal review. The review must produce one of three outcomes: proceed with modified feature engineering, proceed with modified problem framing, or terminate the HGNN research direction and pivot to feature engineering research on the tabular model.

### Phase 5 Gate: HGNN vs XGBoost

If the HGNN model does not achieve an improvement of at least five absolute percentage points over the XGBoost baseline on HR@10 on the in-distribution simulation test set, the graph structure is not providing meaningful additional signal over the flat feature vector and the HGNN is not promoted to the operational pipeline. The XGBoost model becomes the production ranking model.

### Phase 5 Stress Test Gate: Distribution Shift Robustness

If the HGNN achieves the five percentage point improvement over XGBoost on the in-distribution test set but drops by more than fifteen absolute percentage points on HR@10 on any single out-of-distribution stress test population, the model is considered fragile to population assumption changes. It is not deployed operationally until the source of degradation is identified and mitigated. A fragile model that performs well in simulation but degrades on real events is worse than a robust but slightly weaker classical heuristic.

---

## Out of Scope

The following capabilities are explicitly outside the scope of GravLens-MMA at every phase of development.

Real-time astronomical image subtraction and transient detection. GravLens ranks candidate host galaxies. It does not process telescope images, perform difference imaging, or identify transient sources within images.

Kilonova spectral classification. GravLens does not classify spectra or photometry of detected transients. It operates entirely upstream of any optical detection.

Automated telescope control. GravLens produces observation schedules as structured data outputs. It does not send commands to telescope control systems, does not interface with telescope mount controllers, and does not perform any automated observatory operations.

Electromagnetic counterpart confirmation. GravLens ranks candidates for observation. Confirmation that an observed transient is the kilonova counterpart requires human expert judgment and is outside the system boundary.

Gravitational wave parameter estimation. GravLens consumes the published BAYESTAR sky maps and distance posteriors as inputs. It does not perform GW signal analysis, matched filtering, or parameter estimation.

Hubble constant measurement or cosmological inference. GravLens is an observation prioritization tool, not a cosmological analysis platform.

Multi-telescope joint scheduling. The Phase 6 scheduler optimizes an observation sequence for a single observatory configuration at a time. Joint optimization across multiple observatories with shared target lists and communication overhead is not in scope.

---

## Open Questions at Phase 0

The following questions are unresolved at the start of Phase 1 and will be answered empirically as data is ingested and explored.

What is the actual HR@10 of the classical heuristic on the subset of O4 events that have plausible host galaxy associations documented in the literature? This number calibrates the floor against which all improvements are measured and must be established empirically, not assumed from published values that may use different candidate set definitions.

What fraction of O4 BNS and NSBH candidate events have at least one GLADE+ galaxy within the 90 percent credible volume and within three standard deviations of the distance posterior? Events where the true host is not in the catalog at all cannot be evaluated and must be excluded from the test set. Knowing this exclusion fraction is important for understanding the scope of the evaluation.

What is the typical candidate set size — the number of GLADE+ galaxies passing the 99 percent credible volume and three-sigma distance filter — for O4 events at distances between 100 and 300 megaparsecs? This number directly determines the graph construction time and memory requirements for Phase 5.

What is the distribution of completeness fractions across GLADE+ galaxies within typical O4 localization volumes? If the majority of candidates have completeness fractions above 0.7, the incompleteness problem may be less severe than anticipated. If a large fraction fall below 0.5, the completeness masking is critical and must be treated with high priority in Phase 1.

What is the wall-clock time for a full spatial crossmatch against a GLADE+ PostgreSQL database with HEALPix indexing for a typical O4 sky map with a 1000 square degree localization area? This latency measurement from Phase 1 determines whether the Phase 2 crossmatch pipeline can meet the 60-second end-to-end latency budget.

---

## Phase 0 Completion Checklist

This phase is complete when all of the following artifacts exist in the repository, have been reviewed, and have been committed to the main branch.

This research design document is finalized and all sections are complete.

The data dictionary document is complete with all field names, types, units, and source specifications locked.

The architecture document is complete describing all three system layers and the fallback cascade.

The database schema document is complete describing all five tables in plain English with all column specifications.

The completeness masking methodology document is complete with luminosity function parameters and validation criteria specified.

The simulation design document is complete with all three stress test population parameter sets locked and the distribution shift failure criterion formally defined.

The experiments log template is in place with the required fields specified and no experiment entries yet populated.

The repository directory structure exists with all directories created, all gitignore files in place, and all configuration file templates present with placeholder values.

No Python source files exist yet. Phase 1 begins only after this checklist is fully satisfied.
