# Lawful free/open quantum access routes — 2027-01-01

Status: desk research only. No account created, signup submitted, provider contacted, credit claimed, job submitted, or spend authorized. Availability, eligibility, device inventory, calibration, and terms can change; recheck the linked primary source immediately before any future submission.

## Executive disposition

1. **IBM Quantum Open Plan — strongest direct route for an individual pilot.** Free real-QPU access is capped at the equivalent of 10 minutes per rolling 28-day window, in the us-east region. IBM's March 2026 announcement makes Heron r2 `ibm_kingston` available to Open Plan users. The standard allocation remains 10 minutes per 28 days. A one-time promotion can provide 180 minutes over 12 months after a non-trial account uses 20 minutes in a rolling 12-month period; it is opt-in and not assumed here. IBM's fair-share scheduler does not guarantee queue completion order or an execution time. This is a calibration/pilot route, not enough guaranteed capacity for a large multi-arm paper by itself.

2. **Open Quantum Public Compute — alternative individual route with promotional credits.** Current provider documentation advertises $50 of free Spark credits per account, refreshed every 90 days, no credit card, usable only on the Public execution plan. Job price is quoted before submission; actual cost depends on backend and shots. Public Compute is routed through qBitTensor Labs and is described as anonymizing circuits, results, and metadata for a shared data repository. The platform paper says public-tier users contribute anonymized aggregated circuits/results/metadata and must cite the paper in resulting publications. This is NOT a zero-disclosure/private route. Treat the circuit and result as disclosed to a third-party public compute network; do not submit anything confidential. No use is authorized by this report.

3. **Academic/institutional programs — potentially more capacity, but eligibility-gated.**
   - IBM Quantum Credits: free project-based QPU time for eligible research projects; application must be associated with an eligible research institution and submitted by a faculty member or research lead. IBM says successful proposals typically target utility-scale work above about 30 qubits and demonstrate progress in 3–10 QPU hours. This is not an individual walk-up grant.
   - qBraid QUEST: Spring 2027 applications are listed as open through 2027-01-15. It provides free hardware access to professors and students through participating courses; professor-led application, course/institution participation required. Up to $5,000 course credits and 25+ devices are advertised. It is not an individual independent-researcher entitlement.
   - IonQ Research Credits: up to $10,000 for qualified academics. Eligibility is academic; no grant is assumed.
   - NERSC QCAN: approved NERSC research users/projects can receive partner QPU access, including IBM and QuEra. Requires institutional/NERSC eligibility and proposal selection.
   - Berkeley Lab AQT: its current official page says the User Program is being restructured and does not plan its usual annual open call. Earlier program material describes no-cost access for non-proprietary work intended for publication, but that older call is not evidence that applications are currently open. Do not treat AQT as an immediately available route.

## Provider comparison

| Route | Free access actually documented | Hardware / scale | Eligibility and limits | Terms / practical caveats |
|---|---|---|---|---|
| IBM Quantum Open Plan | Up to 10 QPU minutes per 28-day rolling window | `ibm_kingston` Heron r2: 156 programmable qubits; basis gates include CZ, RZ, RZZ, SX, X; current calibration dashboard exposes 2Q/readout errors, T1/T2 and queue state | Individual Open Plan; us-east. Queue timing is not guaranteed. IBM publishes service job limits; per-job output cap is 4.7B classical bits for current Executor/Sampler/Estimator path. | Free plan only. Do not select any paid instance. 180-minute promotion is conditional/opt-in and not presumed. |
| Open Quantum Public Compute | $50 Spark credits per new account, refreshed every 90 days; no card stated | Aggregates access to IonQ, Rigetti, IQM, AQT; actual device/qubit/gate capabilities depend on selected backend | Public plan only for Spark credits. Exact per-job credit quote is available before submission. | Public network routes through qBitTensor Labs; anonymized circuits/results/metadata contribute to shared repository; publication citation requested/required by platform paper. Not private / not zero-disclosure. |
| qBraid Free | Free IDE/simulators and 100 CPU hours/month; 100 jobs/day per simulator (25 circuits on GPU simulators); no card advertised | Platform lists 20+ QPUs and simulators, but QPU jobs are separately priced or funded by a program/provider | Individual free tier for development; hardware access is not included as an unlimited free allocation. | Separate Open Quantum account/credits can be linked; qBraid credits and provider credits are distinct. |
| qBraid QUEST | Free course access; up to $5,000 course credits advertised | 25+ devices; multi-vendor | Professor/course application; Spring 2027 application deadline shown as 2027-01-15; student access through participating course | Educational program with feedback/data collection; not an individual QPU grant. |
| IonQ Cloud | Free simulator access; simulators documented up to 29 qubits | IonQ QPU access is separately priced / requires access; academic research credits up to $10,000 | Academic eligibility for research-credit program | Free account does not imply free QPU execution. |
| NERSC QCAN | Selected projects receive access through program | IBM superconducting; QuEra Aquila analog and Gemini digital access described by NERSC | Approved NERSC users and competitive project proposals | Institutional program; not public walk-up access. |
| Berkeley Lab AQT User Program | Historical no-cost non-proprietary publication route | Superconducting testbed; actual current device configuration must be confirmed | Program currently restructuring; no usual annual open call planned | Not currently an actionable open-call route. |

## Simulator routes

- **Local Qiskit Aer**: open-source local simulator with statevector, density-matrix, stabilizer, MPS and tensor-network methods; realistic noise-model support. It is classical simulation, not hardware execution. Aer is currently described by its maintainers as in reduced-maintenance mode.
- **Amazon Braket SDK local simulator**: free local simulation; actual capacity is constrained by local memory/runtime. AWS Free Tier documentation historically includes one hour/month of on-demand simulator time, but on-demand managed simulators are billed after any eligible free allocation; hardware is separately billed. Do not use AWS without a verified zero-cost quote and explicit approval.
- **qBraid Free simulators**: free simulator options are listed, including QIR, MIMIQ state-vector/MPS, IonQ simulator, Quantinuum emulator/syntax checker and QVM. Free-plan daily job/circuit limits apply; check live plan details.
- **Open Quantum beta simulators**: online Cirq/qsim, Qiskit Aer, Quantum Rings and PennyLane simulator endpoints are listed as free during beta. Confirm beta status and data terms before use.
- **IonQ simulator**: free access is described for up to 29 qubits; hardware is not included.

## IQP Vortex hardware fit

The frozen Build 1 contract is quadratic IQP:
`H^n · diag(exp(i f2(z))) · H^n`, with one-body Z phases and two-body ZZ phases. It is structurally compatible with IBM Heron native `rz` and `rzz` operations; Hadamards must be transpiled into the backend basis. This is a useful fit, but not a promise of shallow execution: hardware connectivity can require routing/SWAPs, and transpilation can materially increase two-qubit count and depth.

The current public IBM resource page reports 156 programmable qubits for `ibm_kingston`, Heron r2, and basis gates including `cz`, `rz`, `rzz`, `sx`, and `x`. One captured calibration view reported median two-qubit error about 1.886e-3, median readout error about 1.080e-2, median T1 about 257.97 microseconds and median T2 about 127.74 microseconds. These are volatile calibration observations, not fixed specifications; every run must archive the calibration snapshot for the exact backend and timestamp.

## Recommendation under current constraints

- Keep the repo work offline/research-only. No signup, provider account linking, credits claim, job submission, or contact.
- Prepare an IBM Open Plan 20-qubit calibration circuit as a later, explicitly authorized pilot. The free allocation and device availability must be rechecked before submission.
- Treat Open Quantum as an optional route only after explicitly accepting the public-network disclosure and citation terms. Its free credits are not equivalent to private, zero-telemetry execution.
- For a larger-than-30-qubit publication experiment, prioritize a qualified institutional grant (IBM Quantum Credits / NERSC / QUEST / IonQ credits) only if the actual affiliation criteria can be met. No eligibility is inferred.
- Simulators are for circuit validation, noise sweeps, and classical attack screening; never label their outputs as physical-device data.

## Primary sources (accessed 2027-01-01)

- IBM plans and Open Plan limits: https://qiskit.qotlabs.org/docs/guides/plans-overview
- IBM Open Plan expansion and `ibm_kingston` availability: https://www.ibm.com/quantum/blog/open-plan-updates
- IBM current QPU details/calibration: https://quantum.cloud.ibm.com/computers?system=ibm_kingston&type=Heron
- IBM fair-share queue behavior: https://quantum.cloud.ibm.com/docs/en/ibm-quantum-platform/fair-share-scheduler
- IBM job limits: https://quantum.cloud.ibm.com/docs/en/ibm-quantum-compute/job-limits
- IBM Quantum Credits eligibility: https://www.ibm.com/quantum/quantum-credits
- Open Quantum credits and expiration: https://docs.openquantum.com/concepts/credits/
- Open Quantum public/private terms and pricing: https://www.openquantum.com/pricing
- Open Quantum platform/public-data description: https://www.openquantum.com/Open_Quantum__Democratizing_Access_to_Quantum_Computing_Resources_Final.pdf
- qBraid free plan and QPU billing distinction: https://qbraid.com/pricing
- qBraid QUEST eligibility/deadline: https://quest.qbraid.com/
- IonQ simulator and cloud access: https://docs.ionq.com/
- IonQ academic credits: https://www.ionq.com/programs/research-credits
- NERSC QCAN: https://www.nersc.gov/what-we-do/resources/quantum-computing-access
- AQT current user program status: https://aqt.lbl.gov/about-aqt/collaborate-with-us/
- Qiskit Aer: https://github.com/Qiskit/qiskit-aer
- Amazon Braket pricing/simulators: https://aws.amazon.com/braket/pricing/
