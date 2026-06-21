# GravLens-MMA: Experiment Tracking Log

This document houses the formal record of all modeling experiments. No model configuration is promoted to production without a populated, peer-reviewed entry in this log.

---

## 1. Experiment Entry Schema

Every experiment must fill out the following template.

```markdown
### EXP-[ID]: [Descriptive Title]

* **Date**: YYYY-MM-DD
* **Operator**: [Name/GitHub User]
* **Git Commit Hash**: `[commit_hash]`
* **Model Tier**: XGBoost / Bipartite-HGNN / Ablation-GNN
* **Key Architecture / Hyperparameters**:
  * Learning Rate:
  * Batch Size:
  * Conv Layers / Dimensions:
  * XGBoost Objective / Max Depth:
* **Features Included**:
  * Galaxy Nodes:
  * Tile Nodes (if GNN):
  * Edges (if GNN):

#### Evaluation Dataset
* **Training Set**: [Nominal Population ID, e.g., nominal_train]
* **Validation/Test Set**: [In-Distribution Test / Out-of-Distribution Stress Set]

#### Key Metrics (Mean ± Standard Error)

| Metric | Overall | Well-Localized (<200 deg²) | Moderately Localized (200-800 deg²) | Poorly Localized (>800 deg²) |
| :--- | :--- | :--- | :--- | :--- |
| **HR@5** | | | | |
| **HR@10** | | | | |
| **MRR** | | | | |
| **Median Rank**| | | | |
| **OBR@10** | | | | |
| **OBR@20** | | | | |
| **OBR@50** | | | | |

#### Validation Gates Checklist
- [ ] **Phase 3 XGBoost Gate** (XGBoost HR@10 - Heuristic HR@10 >= 5.0%? Diff: _____%)
- [ ] **Phase 5 HGNN Gate** (HGNN HR@10 - XGBoost HR@10 >= 5.0%? Diff: _____%)
- [ ] **Phase 5 Stress Test Gate** (Max OOD degradation on HR@10 <= 15.0%? Max Diff: _____%)

#### Verdict
* **Status**: [PROMOTED TO PRODUCTION / ARCHIVED / REJECTED]
* **Operational Notes**: [Describe feature importances, message passing behavior, ablation findings, and failure profiles.]
```

---

## 2. Completed Experiment Entries

*(No entries populated yet. Entries begin during Phase 3 modeling.)*
