# GravLens-MMA: Spatial Bipartite Graph Schema Specification

This document defines the formal contract for the bipartite heterogeneous graph schema utilized in the Phase 5 Graph Neural Network (HGNN). Any modification to this schema must be logged as a model version change.

---

## 1. Graph Topology

The graph constructed for each GW event is a bipartite heterogeneous graph containing two node types ($\mathcal{V}_G$, $\mathcal{V}_T$) and a bidirectional edge type ($\mathcal{E}_{G \leftrightarrow T}$). The scope of the graph is purely spatial.

```mermaid
graph LR
    subgraph Tile Nodes [Tile Nodes: V_T]
        Tile[Tile Node: NSIDE 64 Pixel]
    end

    subgraph Galaxy Nodes [Galaxy Nodes: V_G]
        Gal1[Galaxy 1 Node]
        Gal2[Galaxy 2 Node]
    end

    Gal1 -->|Edge: G_to_T| Tile
    Tile -->|Edge: T_to_G| Gal1
    Gal2 -->|Edge: G_to_T| Tile
    Tile -->|Edge: T_to_G| Gal2
```

---

## 2. Node Schema & Features

### Galaxy Nodes ($\mathcal{V}_G$)

Each galaxy node represents a candidate host galaxy extracted from the GLADE+ catalog within the 99% credible volume of the GW localization.

| Feature Index | Feature Name                  | Type   | Unit          | Description                                        | Source / Formula                                                                  |
| :------------ | :---------------------------- | :----- | :------------ | :------------------------------------------------- | :-------------------------------------------------------------------------------- |
| `x_g[0]`    | `gw_pixel_probability`      | float  | probability   | BAYESTAR probability density at the galaxy's pixel | Sky map FITS (NSIDE 512)                                                          |
| `x_g[1]`    | `distance_likelihood_score` | float  | likelihood    | Volume-density distance term (Amendment A1)        | $\hat N \cdot \mathcal{N}(d_{\text{galaxy}} \mid \mu_{\text{pixel}}, \sigma_{\text{eff}})$ |
| `x_g[2]`    | `b_band_luminosity_solar`   | float  | $L_{\odot}$ | Solar absolute B-band luminosity                   | Computed from catalog B-mag                                                       |
| `x_g[3]`    | `stellar_mass_proxy_solar`  | float  | $M_{\odot}$ | Stellar mass proxy                                 | $L_{\text{B}} \times 1.4$                                                       |
| `x_g[4]`    | `completeness_fraction`     | float  | ratio         | Survey completeness at galaxy position             | Phase 1 completeness surface                                                      |
| `x_g[5]`    | `extinction_flag`           | binary | flag          | Galactic plane exclusion flag                      | $1$ if $\mid b \mid < 10^\circ$, else $0$                                   |
| `x_g[6]`    | `distance_ratio`            | float  | ratio         | Distance normalized to map mode                    | $d_{\text{galaxy}} / d_{\text{mode}}$                                           |
| `x_g[7]`    | `luminosity_dominance`      | float  | ratio         | Luminosity dominance in tile                       | $L_{\text{B, galaxy}} / \sum_{k \in \text{Tile}} L_{\text{B}, k}$               |

### Tile Nodes ($\mathcal{V}_T$)

Each tile node represents a HEALPix pixel at resolution NSIDE 64 (area $\approx 0.84\text{ deg}^2$) containing one or more candidate galaxies.

| Feature Index | Feature Name                | Type    | Unit             | Description                       | Aggregation Formula                                                  |
| :------------ | :-------------------------- | :------ | :--------------- | :-------------------------------- | :------------------------------------------------------------------- |
| `x_t[0]`    | `total_gw_probability`    | float   | probability      | Total GW probability mass in tile | Sum of NSIDE 512 pixel probabilities                                 |
| `x_t[1]`    | `candidate_count`         | integer | count            | Number of candidate galaxies      | Count of connected$\mathcal{V}_G$ nodes                            |
| `x_t[2]`    | `total_b_band_luminosity` | float   | $L_{\odot}$    | Sum of member luminosities        | $\sum_{g \in \mathcal{V}_{G, t}} L_{\text{B}, g}$                  |
| `x_t[3]`    | `mean_completeness`       | float   | ratio            | Mean member completeness fraction | $\frac{1}{C}\sum_{g \in \mathcal{V}_{G, t}} \text{completeness}_g$ |
| `x_t[4]`    | `angular_area_deg2`       | float   | $\text{deg}^2$ | Area of NSIDE 64 pixel            | Constant$\approx 0.838$                                            |

---

## 3. Edge Schema & Features

Edges represent spatial membership of a galaxy candidate in a tile.

### Galaxy-to-Tile Edges ($\mathcal{E}_{G \rightarrow T}$)

| Edge Feature     | Type  | Unit   | Description                                              | Formula                                                                          |
| :--------------- | :---- | :----- | :------------------------------------------------------- | :------------------------------------------------------------------------------- |
| `edge_attr[0]` | float | ratio  | Galaxy B-band luminosity contribution to tile            | $L_{\text{B, galaxy}} / \sum_{k \in \text{Tile}} L_{\text{B}, k}$              |
| `edge_attr[1]` | float | arcmin | Angular offset between galaxy position and tile centroid | $\arccos(\mathbf{r}_{\text{galaxy}} \cdot \mathbf{r}_{\text{tile\_centroid}})$ |

---

## 4. Message Passing Schema

The forward propagation performing graph convolutions consists of two distinct rounds of message passing implemented using PyTorch Geometric's `HeteroConv`.

```mermaid
sequenceDiagram
    participant G as Galaxy Node (V_G)
    participant T as Tile Node (V_T)
    Note over G,T: Graph Construction (Phase 5)
  
    rect rgb(240, 240, 250)
        Note over G,T: Round 1: Tile-to-Galaxy Message Passing
        T->>G: Co-location Context (Total probability, member count)
        Note over G: Update Galaxy representations
    end
  
    rect rgb(250, 240, 240)
        Note over G,T: Round 2: Galaxy-to-Tile Message Passing
        G->>T: Competitor Properties (Luminosity-weighted updates)
        Note over T: Update Tile representations
    end

    Note over G: MLP Readout Layer outputs scalar ranking score
```

### Round 1: Tile-to-Galaxy ($\mathcal{V}_T \rightarrow \mathcal{V}_G$)

* **Message**: $\mathbf{m}_{t \rightarrow g} = \text{Linear}( [\mathbf{h}_t \mid\mid \mathbf{e}_{g,t}] )$
* **Aggregation**: $\mathbf{a}_g = \text{Sum}( \{ \mathbf{m}_{t \rightarrow g} \} )$
* **Update**: $\mathbf{h}_g^{(1)} = \text{GRU}( \mathbf{h}_g^{(0)}, \mathbf{a}_g )$

### Round 2: Galaxy-to-Tile ($\mathcal{V}_G \rightarrow \mathcal{V}_T$)

* **Message**: $\mathbf{m}_{g \rightarrow t} = \text{Linear}( [\mathbf{h}_g^{(1)} \mid\mid \mathbf{e}_{g,t}] ) \times \text{edge\_attr}[0]$ (weighted by B-band luminosity fraction)
* **Aggregation**: $\mathbf{a}_t = \text{Mean}( \{ \mathbf{m}_{g \rightarrow t} \} )$
* **Update**: $\mathbf{h}_t^{(1)} = \text{GRU}( \mathbf{h}_t^{(0)}, \mathbf{a}_t )$

### Readout (Galaxy Node Score Generation)

Following Round 2, the updated representation of each galaxy node $\mathbf{h}_g^{(2)}$ is mapped to a scalar rating score using a two-layer Multi-Layer Perceptron (MLP) with ReLU activations:

$$
\text{Score}(g) = \text{Linear}(\text{ReLU}(\text{Linear}(\mathbf{h}_g^{(2)})))
$$

This score determines the candidate's final place in the priority ranking.
