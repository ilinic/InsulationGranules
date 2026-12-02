# Shape and Size Optimization of Loose-Fill Hollow Plastic Insulation Granules via GPU Discrete Element Method

**Author:** Artem Muravev  
**Date:** December 2, 2026  
**Repository:** https://github.com/ilinic/InsulationGranules  

## Abstract

Loose-fill hollow plastic granules manufactured from recycled plastic are a promising thermal insulation material for building wall cavities, where thermal performance and material cost depend on a trade-off between outer packing fraction ($\phi$) and shell surface-to-volume ratio ($S/V$). Using GPU-accelerated Discrete Element Method simulations (**BlazeDEM**, developed by **Nicolin Govender**) of gravitational pouring into a $1.0 \times 1.0125 \times 0.2\text{ m}$ wall cavity ($\mu = 0.5$, $\text{COR} = 0.5$), we evaluated 13 convex candidate shapes—including Platonic solids (tetrahedron, cube, octahedron, dodecahedron, icosahedron), spheres, and oblate/prolate/triaxial ellipsoids—followed by a high-count ($45{,}000$ particles) refinement and a particle-size sweep ($d_{\text{eq}} \approx 12.9\text{–}69.4\text{ mm}$). Contrary to intuition from frictionless or vibrated packings, regular tetrahedra yielded the lowest random-pour packing fraction ($\phi_{\text{plateau}} = 0.5479$) due to edge/vertex jamming under realistic plastic friction. Smooth oblate ellipsoids with axis ratio $1 : 1 : 0.60$ achieved the highest packing fraction ($\phi_{\text{plateau}} = 0.6327$, $\phi_{\text{max}} = 0.6389$ at $45{,}000$ particles, outperforming the $56{,}389$-sphere reference $\phi_{\text{plateau}} = 0.6283$) while also offering a lower surface-to-volume ratio ($S/V = 653.6\text{ m}^{-1}$ vs. $776.4\text{ m}^{-1}$ for the smaller reference sphere). A size sweep in the $200\text{ mm}$ cavity shows that packing fraction remains high ($\phi_{\text{plateau}} = 0.6095$) down to $d_{\text{eq}} = 25.8\text{ mm}$ ($\sim 7.8$ granules across the $200\text{ mm}$ wall thickness) before wall effects cause a steep drop ($\phi_{\text{plateau}} = 0.5102$ at $d_{\text{eq}} = 69.4\text{ mm}$). Balancing packing density, polymer consumption, and pore-scale natural convection suppression, we select an **oblate ellipsoid ($1 : 1 : 0.60$) with $d_{\text{eq}} = 19.0\text{ mm}$** ($D_{xy} = 22.58\text{ mm}$, $H_z = 13.55\text{ mm}$) as the final recommended granule geometry.

---

## 1. Introduction & Problem Formulation

Hollow closed-shell granules made from recycled plastic can be poured into standard building wall cavities ($200\text{ mm}$ depth). For a thin uniform shell of thickness $t$ and polymer density $\rho_{\text{plastic}}$, the plastic volume fraction per unit wall volume is approximately:

$$\frac{V_{\text{plastic}}}{V_{\text{wall}}} \approx \phi \cdot \left(\frac{S}{V}\right) \cdot t$$

where $\phi$ is the outer packing fraction of the granules and $S/V$ is the surface-to-volume ratio of a single granule. Maximizing $\phi$ reduces void space and air convection, while minimizing $S/V$ reduces polymer consumption and cost.

## 2. Simulation Setup & Methodology

- **Solver:** **BlazeDEM** GPU `ConvexPoly` solver (by **Nicolin Govender** [1, 2]), Hertz-Spring-Dashpot normal contact, Mindlin tangential contact, rolling velocity resistance, $\Delta t = 4\times 10^{-5}\text{ s}$.
- **Material (`Plastic` / `RockWall`):** Particle density $1500\text{ kg/m}^3$, Young's modulus $10^8\text{ Pa}$, Poisson's ratio $0.3$, restitution $\text{COR} = 0.5$, sliding friction $\mu = 0.5$, rolling resistance $0.005$.
- **Container:** Rectangular cavity $X \in [-0.5, 0.5]\text{ m}$, $Y \in [0, 1.0125]\text{ m}$, $Z \in [-0.1, 0.1]\text{ m}$ (cross-sectional area $A_{XZ} = 0.2\text{ m}^2$, cavity thickness $W = 200\text{ mm}$).
- **Polydispersity:** Particle size scaling uniformly distributed in $[75\%, 100\%]$ of `MaxDiameter`.
- **Early-Stop & Packing Metric:** Simulations were monitored in-container and stopped once settled ($\text{AvgVel} \le 0.001\text{ m/s}$ for 3 consecutive $0.05\text{ s}$ intervals after $t \ge 0.60\text{ s}$). Cumulative packing fraction $\phi(Y) = \sum_{y_i \le Y} V_i / (A_{XZ} Y)$ was computed from the final VTU cell centroids and volumes, skipping the bottom 3 particle layers to exclude bottom-wall boundary effects and trimming the top-surface drop-off. We report $\phi_{\max}$ (peak of trimmed $\phi(Y)$) and $\phi_{\text{plateau}}$ (median of the upper half of the stabilized curve).

## 3. Results

### 3.1. Shape Screening (15,000 Particles)

| Shape | `phi_plateau` | `phi_max` | $S/V$ ($\text{m}^{-1}$) |
|---|---:|---:|---:|
| Oblate ellipsoid (`1:1:0.70`) | **0.6058** | **0.6121** | 656.9 |
| Oblate ellipsoid (`1:1:0.60`) | **0.6054** | **0.6120** | 656.9 |
| Oblate ellipsoid (`1:1:0.65`) | **0.6027** | 0.6084 | 657.5 |
| Oblate ellipsoid (`1:1:0.55`) | **0.6023** | 0.6104 | **655.3** |
| Oblate ellipsoid (`1:1:0.50`) | 0.5984 | 0.6070 | 656.9 |
| Regular icosahedron | 0.5841 | 0.5908 | 688.8 |
| Regular octahedron | 0.5823 | 0.5898 | 737.8 |
| Cube | 0.5820 | 0.5897 | 737.8 |
| Sphere (48-tri control) | 0.5775 | 0.5821 | 725.6 |
| Regular dodecahedron | 0.5724 | 0.5774 | 744.8 |
| Regular tetrahedron | 0.5479 | 0.5569 | 673.1 |

Under realistic gravitational pouring with friction ($\mu = 0.5$), sharp-edged polyhedra—especially regular tetrahedra—jammed upon contact and formed loose arches, whereas smooth oblate ellipsoids rolled/reoriented into significantly denser packings.

### 3.2. High-Count Verification (45,000+ Particles)

| Shape | Particles | `phi_plateau` | `phi_max` | $S/V$ ($\text{m}^{-1}$) |
|---|---:|---:|---:|---:|
| **Oblate ellipsoid (`1:1:0.60`)** | 45,000 | **0.6327** | **0.6389** | **653.6** |
| Oblate ellipsoid (`1:1:0.65`) | 45,000 | 0.6311 | 0.6385 | 659.0 |
| Oblate ellipsoid (`1:1:0.70`) | 45,000 | 0.6306 | 0.6360 | 665.5 |
| Triaxial ellipsoid (`1:0.85:0.60`) | 45,000 | 0.6304 | 0.6365 | 610.4 |
| Sphere (`SimStep_P2` reference) | 56,389 | 0.6283 | 0.6314 | 776.4 |

### 3.3. Size Sweep in the 200 mm Cavity (`Oblate 1:1:0.60`)

| Case | $d_{\text{eq}}$ (mm) | $W / d_{\text{eq}}$ | `phi_plateau` | `phi_max` | $S/V$ ($\text{m}^{-1}$) | Plastic Vol. ($t=0.5\text{ mm}$) |
|---|---:|---:|---:|---:|---:|---:|
| `cand_oblate_060_45k` | 12.90 | 15.5 | **0.6327** | **0.6389** | 653.6 | 206.8 L/m³ |
| `size_060_s200` | 25.76 | 7.8 | **0.6095** | 0.6173 | 328.5 | **100.1 L/m³** |
| `size_060_s280` | 36.15 | 5.5 | 0.5906 | 0.6134 | 233.2 | 68.9 L/m³ |
| `size_060_s400` | 51.79 | 3.9 | 0.5730 | 0.5992 | 161.8 | 46.4 L/m³ |
| `size_060_s550` | 69.44 | 2.9 | 0.5102 | 0.5646 | 126.9 | 32.4 L/m³ |

### 3.4. Final Recommended Candidate (`d_eq = 19.0 mm`, `Oblate 1:1:0.60`)

While $d_{\text{eq}} = 25.8\text{ mm}$ halves plastic consumption relative to $12.9\text{ mm}$, larger interstitial pores increase the risk of pore-scale natural convection (Rayleigh number $Ra \propto d_{\text{pore}}^3$). Choosing **$d_{\text{eq}} = 19.0\text{ mm}$** (between $18$ and $20\text{ mm}$, giving $W / d_{\text{eq}} = 10.5$ granules across the $200\text{ mm}$ wall) keeps pores small to suppress convection while retaining high packing density ($\phi \approx 0.62$, interpolated) and low polymer consumption:

- **Geometry:** Smooth oblate ellipsoid, axis ratio **$1 : 1 : 0.60$** (`models/optimal_oblate_060_19mm.stl`)
- **Outer dimensions:** Major diameter $D_{xy} = \mathbf{22.58\text{ mm}}$, thickness $H_z = \mathbf{13.55\text{ mm}}$
- **Volume & Surface:** $V = 3.591\text{ cm}^3$, $S = 11.924\text{ cm}^2$, $S/V = 332.0\text{ m}^{-1}$ (cutting plastic usage by $\sim 49\%$ vs. $12.9\text{ mm}$ granules at equal shell thickness)

## 4. Conclusions & Limitations

1. **Optimal Shape:** An oblate ellipsoid with axis ratio **$1 : 1 : 0.60$** provides the highest random-pour packing density ($\phi_{\text{plateau}} = 0.6327$, $\phi_{\text{max}} = 0.6389$) among tested convex geometries.
2. **Optimal Practical Size:** $d_{\text{eq}} = \mathbf{19.0\text{ mm}}$ ($D_{xy} = 22.58\text{ mm}$, $H_z = 13.55\text{ mm}$) balances high packing density, low polymer consumption, and small pore size for $200\text{ mm}$ wall cavities.
3. **Limitations:** Single-seed runs per geometry/size; no mechanical vibration/compaction was applied; coupled thermal conductivity (conduction, radiation, and pore-scale natural convection) was not directly simulated and remains future work.

## References

1. Govender, N., Wilke, D. N., & Kok, S. (2016). Blaze-DEMGPU: Modular high performance DEM framework for the GPU architecture. *SoftwareX*, 5, 62–66. https://doi.org/10.1016/j.softx.2016.04.004
2. Govender, N. BlazeDEM GPU Discrete Element Method Solver (2025 V11), https://blazecomputing.co.uk/.
3. Donev, A., et al. (2004). Improving the Density of Jammed Disordered Packings Using Ellipsoids. *Science*, 303(5660), 990–993.
