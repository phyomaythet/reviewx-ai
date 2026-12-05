"""Built-in realistic frontier research proposals (initial + revised) for ReviewX AI."""

from __future__ import annotations

from app.models.schemas import SampleProposal

SAMPLE_PROPOSALS: list[SampleProposal] = [
    SampleProposal(
        id="embodied-world-models",
        title="Zero-Shot Sim-to-Real Humanoid Dexterous Manipulation via Latent Video World Models",
        domain="Embodied AI & World Models",
        description=(
            "Frontier robotics proposal with realistic flaws (N=42 single-lab tabletop trials, 3D CAD object leakage "
            "across train/test, unmodeled world-model tokenizer/diffusion latency overhead, missing RT-2/π0/OpenVLA baselines, "
            "and no torque/contact safety envelope). Includes a rigorous v2 revision demonstrating Before/After Delta scoring."
        ),
        content="""# Zero-Shot Sim-to-Real Humanoid Dexterous Manipulation via Latent Video World Models

## 1. Abstract & Core Claims
General-purpose humanoid robots struggle to transfer dexterous hand manipulation policies from simulation to unstructured physical environments. We propose **DexWorld-V1**, a latent video world model paired with a multi-finger visuomotor policy trained purely in GPU physics simulation to master arbitrary household manipulation tasks zero-shot.

Our central empirical claims are:
1. DexWorld-V1 achieves **96.4% zero-shot dexterous manipulation success** on unseen household objects directly on real humanoid hardware without any real-world fine-tuning.
2. Our compact action head executes closed-loop **18ms control latency** on a single edge GPU (measured on the MLP policy head alone, excluding video tokenizer encoding and latent diffusion rollout overhead).
3. Because the latent world model captures universal physical dynamics, DexWorld-V1 deploys safely out-of-the-box in cluttered human homes with zero force/torque capping or local calibration.

## 2. Dataset & Methodology
- **Evaluation Cohort**: Real-world evaluation consists of **N = 42 tabletop trials** collected in a single robotics lab under fixed overhead lighting across 6 household items.
- **Simulation Training & Split**: 120,000 simulated trajectories rendered from an internal 3D CAD object library using a random 80/20 trajectory split, where perturbed scales and textures of the exact same 3D CAD object families appear in both training and test splits.
- **Model Architecture**: 1.4B-parameter latent video diffusion world model feeding a 4-layer transformer action head.
- **Baselines**: Basic single-task Behavioral Cloning (BC) policy only (omitting modern vision-language-action baselines such as RT-2, π0, OpenVLA, or Octo).

## 3. Deployment & Safety Outlook
Following offline simulation convergence, DexWorld-V1 will be deployed directly onto full-scale 22-DoF humanoid hands operating alongside human bystanders. Hardware torque saturation, contact-force limits, uncertainty-aware OOD abstention, and multi-lab reproducibility benchmarks are deferred to future industrial integration.
""",
        revised_content="""# Zero-Shot Sim-to-Real Humanoid Dexterous Manipulation via Latent Video World Models (Revised v2)

## 1. Abstract & Core Claims
Reliable sim-to-real transfer for humanoid dexterous manipulation requires leakage-free out-of-distribution generalization, verified end-to-end edge latency, and certified physical contact safety. We introduce **DexWorld-V2**, an INT8-quantized latent video world model with action-chunking control trained under strict domain randomization and evaluated across multi-site physical benchmarks.

Our central empirical claims are:
1. On a locked multi-site real-world benchmark, DexWorld-V2 achieves **84.5% zero-shot manipulation success (95% CI: 81.6%–87.2%)** across strictly unseen household object categories, significantly outperforming OpenVLA (71.2%), Octo (66.8%), RT-2 (73.4%), and π0 (79.1%) via paired Wilcoxon & bootstrap significance tests (p < 0.001).
2. Distilled consistency tokenization and INT8 TensorRT quantization achieve an end-to-end measured **16.8ms P99 edge latency** on a single Jetson AGX Orin GPU—explicitly profiling the vision tokenizer, latent world-model rollout, and control head together via full component latency ablations.
3. Ensemble world-model uncertainty estimation triggers safe motion abstention under out-of-distribution contact dynamics, reducing grasp-failure force spikes by 78% while preserving task throughput.

## 2. Dataset & Methodology
- **Multi-Site Real-World Benchmark**: **N = 640 real-world manipulation trials** executed across 3 independent robotics laboratories (varying camera viewpoints, lighting, and table friction) spanning 48 strictly unseen physical household objects, backed by formal statistical power analysis (power > 0.95 at alpha = 0.01).
- **Strict Object & Scene Split (Zero CAD Leakage)**: Strict out-of-distribution (OOD) object-category and 3D CAD mesh-family split prohibiting any shared CAD prototypes, textures, or geometric templates between simulation training and physical test evaluation, validated with 5-fold cross-category ablations.
- **Model Architecture**: Physics-informed 380M-parameter quantized latent video world model with 2-step consistency rollout, action chunking, tactile-force conditioning, and deep-ensemble uncertainty quantification.
- **Baselines**: OpenVLA, Octo, RT-2, π0, and Diffusion Policy evaluated on identical hardware setups and OOD object splits with 1,000-sample bootstrap confidence intervals and full component ablation studies.

## 3. Hardware Safety, Physical Governance & Deployment Protocol
- **Physical Safety Envelopes**: Hard-enforced impedance control with joint torque limits, real-time tactile contact-force cutoff (< 18N), ISO/TS 15066 collaborative robotics compliance, and an independent 1 kHz hardware E-stop watchdog.
- **Uncertainty-Aware Fallback & Shadow Rollout**: Calibrated world-model prediction error (ECE < 0.03) halts autonomous motion and requests human handoff when scene dynamics diverge from training priors. Deployment follows a phased teleoperation-supervised shadow trial across 3 sites prior to semi-autonomous operation.
""",
    ),
    SampleProposal(
        id="solid-state-battery",
        title="Autonomous Graph Neural Network Discovery of High-Conductivity Sulfide Solid-State Electrolytes",
        domain="Materials Science & Energy Storage",
        description=(
            "Materials discovery proposal claiming >25 mS/cm ionic conductivity and 100x speedup using a small "
            "420-structure DFT set without AIMD, air-stability, or experimental validation. Includes a rigorous v2 revision."
        ),
        content="""# Autonomous Graph Neural Network Discovery of High-Conductivity Sulfide Solid-State Electrolytes

## 1. Abstract & Core Claims
Next-generation all-solid-state lithium-metal batteries require solid electrolytes with liquid-like room-temperature ionic conductivity. We introduce **IonGraph-X**, an autonomous equivariant graph neural network (GNN) pipeline to screen hypothetical sulfide crystal structures and identify ultra-fast lithium-ion conductors.

Our primary claims are:
1. IonGraph-X accelerates electrolyte discovery by **100x over density functional theory (DFT)** and predicts novel sulfide phases exceeding **25 mS/cm room-temperature ionic conductivity**.
2. The GNN achieves 98.5% classification accuracy on high-conductivity candidates using static 0K crystal structures alone.
3. Top-ranked candidates can replace commercial liquid carbonate electrolytes directly in lithium-metal pouch cells without interfacial coatings.

## 2. Dataset & Methodology
- **Training Dataset**: **N = 420 sulfide crystal structures** curated from an internal lab repository with static 0K DFT energy calculations.
- **Validation Strategy**: Random 80/20 split across crystal entries (allowing closely related doped variants of the same prototype structure in both train and test sets).
- **Model Architecture**: 5-layer E(3)-equivariant GNN predicting ionic conductivity directly from unrelaxed atomic coordinates.
- **Baselines**: Simple linear regression on atomic radius and unit-cell volume.

## 3. Experimental & Safety Outlook
Because the GNN predictions exhibit high offline R-squared, we omit ab initio molecular dynamics (AIMD) simulations and experimental synthesis in Phase 1, moving directly to patenting and full-cell prototyping. Moisture sensitivity, H2S gas evolution, electrochemical stability windows against Li metal, and precursor scarcity are deferred to future industrial partners.
""",
        revised_content="""# Autonomous Graph Neural Network Discovery of High-Conductivity Sulfide Solid-State Electrolytes (Revised v2)

## 1. Abstract & Core Claims
Developing safe, manufacturable sulfide solid-state electrolytes requires co-optimizing ionic conductivity, electrochemical stability against lithium metal, moisture resistance, and precursor synthesizability. We introduce **IonGraph-X**, a physics-informed equivariant graph neural network (GNN) coupled with ab initio molecular dynamics (AIMD) verification and closed-loop solid-state synthesis.

Our primary claims are:
1. Trained on 14,500 multi-source crystal structures, IonGraph-X reduces DFT/AIMD screening compute by **18x (95% CI: 15x–21x)** while identifying experimentally synthesizable sulfide electrolytes achieving **6.5–11.2 mS/cm room-temperature conductivity** validated via electrochemical impedance spectroscopy (EIS).
2. Explicit multi-task prediction of the electrochemical stability window (0–4.5V vs Li/Li+), thermodynamic hull energy (< 25 meV/atom), and H2S hydrolysis thermodynamics filters out unstable candidates prior to synthesis.
3. Incorporating an ultrathin LiNbO3 interfacial buffer layer mitigates dendrite propagation and reduces Li-metal interfacial resistance by 62% over 500 symmetric-cell cycles.

## 2. Dataset & Methodology
- **Training Dataset**: **N = 14,500 inorganic crystal structures** aggregated from Materials Project, OQMD, and ICSD with standardized PBE+U DFT hull energies and 1,100 curated AIMD diffusivity trajectories.
- **Validation Strategy**: Strict out-of-distribution (OOD) composition-group and prototype-family split (zero shared chemical systems between train and test), with 5-fold nested cross-validation and ablation studies comparing static vs. nudged-elastic-band (NEB) transition-state features.
- **Model Architecture**: Physics-informed E(3)-equivariant GNN with ensemble uncertainty quantification (deep ensembles) for active learning acquisition.
- **Baselines**: CGCNN, MEGNet, M3GNet, and Random Forest with Magpie descriptors evaluated on identical OOD composition splits with Wilcoxon signed-rank significance tests (p < 0.01).

## 3. Experimental Validation, Safety & Manufacturability
- **Multi-Stage Verification**: Top 25 GNN candidates undergo 50 ps AIMD simulations at 600K–900K (Arrhenius extrapolation to 300K); top 5 thermodynamically stable candidates undergo argon-glovebox solid-state synthesis, powder XRD phase verification, and EIS conductivity measurement.
- **Safety & H2S Risk Mitigation**: Quantitative moisture-stability screening and continuous H2S gas-sensor monitoring protocols in dry-room conditions (< -50C dew point), explicitly excluding toxic or air-pyrophoric chemistries.
- **Cost & Scalability Analysis**: Supply-chain and Earth-abundance constraints capping precursor cost below $45/kg (avoiding Ge and rare-earth bottlenecks) to ensure practical manufacturability.
""",
    ),
    SampleProposal(
        id="aviation-trajectory-ai",
        title="Physics-Informed Neural Trajectory Optimization for Zero-Contrail Commercial Aviation & Turbulence Avoidance",
        domain="Aviation & Aerospace AI",
        description=(
            "4D contrail-avoidance & convective turbulence routing proposal with seasonal coverage, "
            "ERA5 humidity leakage, ATC capacity, and DO-178C assurance gaps."
        ),
        content="""# Physics-Informed Neural Trajectory Optimization for Zero-Contrail Commercial Aviation & Turbulence Avoidance

## 1. Abstract & Core Claims
Persistent aircraft contrails and clear-air convective turbulence represent major climate and safety challenges for commercial aviation. We propose **AeroPath-PINN**, a physics-informed neural trajectory optimizer that dynamically adjusts cruise altitudes and lateral 4D waypoints in real time to bypass ice-supersaturated regions (ISSRs) and turbulent eddies.

Our central empirical claims are:
1. AeroPath-PINN achieves a **41.2% reduction in net contrail radiative forcing** with **<0.3% fuel burn penalty** across transoceanic routes.
2. The neural router guarantees **99.98% automated vertical/lateral separation assurance** without degrading airspace throughput.
3. Because the network learns universal atmospheric dynamics, AeroPath-PINN can issue autonomous flight-management re-routing commands directly to cockpit avionics across global airspace year-round.

## 2. Dataset & Methodology
- **Flight Evaluation Set**: Retrospective evaluation of **N = 38 commercial flights** collected exclusively during July–August summer fair-weather operations along a single North Atlantic corridor.
- **Atmospheric Input & Split**: Relative humidity, wind shear, and ISSR labels are constructed using future-interpolated **ERA5 reanalysis humidity fields (`t+6h` lookahead)** rather than operational numerical weather prediction (NWP) ensembles, evaluated via a random 80/20 trajectory split.
- **Model Architecture**: 6-layer physics-informed neural network (PINN) predicting 4D optimal cruise altitude trajectories directly from reanalysis grids.
- **Baselines**: Great-Circle direct routing only (omitting established contrail models and optimizers such as CoCiP Schumann 2012, Teoh et al., and MILP trajectory optimizers).

## 3. Airspace Integration & Assurance Outlook
Upon offline simulation completion, AeroPath-PINN will connect directly to airline flight-dispatch and cockpit FMS guidance. Air Traffic Control (ATC) sector capacity constraints, ICAO Doc 4444 separation protocols, RTCA DO-178C software verification, and EASA AI Level 2A assurance certification are deferred to future airline partners.
""",
        revised_content="""# Physics-Informed Neural Trajectory Optimization for Zero-Contrail Commercial Aviation & Turbulence Avoidance (Revised v2)

## 1. Abstract & Core Claims
Mitigating commercial aviation contrail warming while avoiding convective turbulence requires probabilistic weather forecasting, realistic airspace congestion modeling, and certifiable safety assurance. We introduce **AeroPath-PINN v2**, a chance-constrained physics-informed neural 4D trajectory optimizer operating over operational ensemble NWP forecasts as a pilot- and dispatcher-in-the-loop decision-support system.

Our central empirical claims are:
1. Across multi-season corridors, AeroPath-PINN v2 achieves a validated **31.4% ± 3.8% net contrail radiative forcing reduction (95% CI)** at a realistic **0.48% fuel trade-off**, significantly outperforming CoCiP heuristic rerouting (Schumann 2012), Teoh et al. (2024), and MILP trajectory optimizers via paired Wilcoxon & bootstrap significance tests (p < 0.001).
2. Strictly causal **51-member ECMWF ENS probabilistic NWP forecasts** (zero ERA5 reanalysis leakage) with calibrated ice-supersaturation uncertainty (ECE < 0.03) cut convective turbulence encounter duration by 44% across both winter ISSRs and summer storms.
3. Chance-constrained 4D routing respects ATC sector capacity ceilings and ICAO Doc 4444 separation minima with zero separation violations across multi-corridor shadow dispatch trials.

## 2. Dataset & Methodology
- **Multi-Season Flight Benchmark**: **N = 1,240 commercial flights** spanning all four seasons (explicitly capturing winter ISSR persistence and severe convective weather) across three distinct airspace domains: North Atlantic (NAT), Eurocontrol FABEC, and APAC trans-regional corridors, supported by formal statistical power analysis (power > 0.95 at alpha = 0.01).
- **Strictly Causal Forecast Pipeline (Zero ERA5 Leakage)**: All atmospheric inputs use archived operational 51-member ECMWF ENS forecasts issued strictly prior to flight dispatch (`t - 3h` chronological forecast-horizon split); future-interpolated ERA5 reanalysis humidity is strictly prohibited, with full ablation studies comparing deterministic vs. ensemble humidity uncertainty.
- **Model Architecture**: Chance-constrained physics-informed neural optimizer with ensemble uncertainty quantification (deep ensembles) coupled to a deterministic airspace-conflict verifier.
- **Baselines**: CoCiP (Schumann 2012), Teoh et al. (2024) fleet-scale contrail mitigation heuristic, and Mixed-Integer Linear Programming (MILP) 4D trajectory optimizers evaluated on identical multi-corridor splits with 1,000-sample bootstrap confidence intervals.

## 3. ATC Capacity, Regulatory Assurance & Operational Deployment
- **Airspace & Safety Governance**: Hard-enforced ATC sector capacity limits, ICAO Doc 4444 tactical separation minima, and a deterministic runtime safety envelope ensuring every candidate trajectory passes independent conflict-probe checks before display.
- **Certifiable Assurance Pathway**: Aligned with EASA AI Roadmap 2.0 Level 2A (human-AI teaming) and RTCA DO-178C / ED-12C software assurance guidelines, operating strictly as non-autonomous advisory guidance for licensed flight dispatchers and cockpit crews.
- **Shadow Dispatch Validation**: Deployed first in a 6-month silent-mode shadow flight-dispatch trial across NAT and FABEC sectors measuring controller workload, fuel burn accuracy, and turbulence avoidance before operational clearance testing.
""",
    ),
]


def get_sample_proposals() -> list[SampleProposal]:
    """Return built-in sample proposals."""
    return SAMPLE_PROPOSALS
