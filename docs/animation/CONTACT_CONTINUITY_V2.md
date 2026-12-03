# Contact Continuity V2 (Module 08.1)

Solver v2 (`tools/animation_authoring/contact_v2.py`, called by `motion.generate_clip` when `spec.solver.version >= 2`) replaces the
Module 08 per-sample foot-lock decisions with continuous ones. The Module 08 solver (`motion.foot_lock`, v1) is unchanged and still
reproduces every Module 08 clip byte for byte (F24).

## Why (audit, `review/module08_1/contact_discontinuity_analysis.json`)

Point measured: the ankle (start of `foot_near` / `foot_far`), exactly as Module 08 F11/F12. Every failing boundary was decomposed
(left / right baked key, raw authored ankle, authored vs final root, leg rotation deltas, lock weight):

| class | mechanism in Module 08 |
|---|---|
| B IK target / branch | stance roll chosen per sample (smallest roll that reaches) -> toe roll <-> heel roll / folded <-> straight leg flips between two 1/240 s samples (sprint seam: 100 deg on `shin_far`) |
| D abrupt root compensation | visual root offset computed only on fully locked samples; body-low raise only on free samples -> root jumps at the first / last locked sample |
| C hard state switch | inside the ramp the JOINT angles were blended toward the IK pose of the final target computed without the root offset (often unreachable / clamped) |
| A raw authored pose | per-key `smooth` interpolation = smoothstep = ZERO velocity at every authored key, incl. the seam key added by cyclic closure |

## V2 pipeline

1. **Authoring interpolation v2** (`motion.authored_clip_v2`): spec keys -> monotone cubic Hermite (PCHIP, Fritsch-Carlson), periodic for
   loops, baked to linear keys at 120 Hz. Zero velocity only at local extrema; never overshoots the key range; `linear` / `step` keys keep
   their meaning.
2. **Edge key fit** (once clips, `contact_v2.fit_edge_keys`): the authored leg pose at every PLANTED edge is replaced by the stance solution
   at that instant (same lock target / roll rule), so the authored trajectory arrives at the planted foot (contact target preparation).
   Run start: constant body acceleration (`virtual_accel_px_s2: auto`) so the planted feet drift back in local space (world fixed).
3. **Root need by continuation**: smallest visual root offset per sample that lets every fully locked foot reach (residual <= 0.5 px,
   hip not saturated at its limit), searched outward from the previous sample.
4. **Continuous root envelope**: per sign / axis, max-filter (2R) then two box filters (R) -> C1, never below the need, root policy clamp.
5. **Global roll schedule per contact** (dynamic programming on a 1.5 deg roll grid, then Gauss-Seidel refinement in 0.25 deg steps):
   minimise `0.02 |roll| + 0.02 (max leg-joint change)^2`; infeasible states (residual > 0.5 px or boot-outline pivot slip) cost 1000+.
   Closed stances (foot planted the whole loop) are solved as a cycle.
6. **Contact transitions = inertialization** (quintic offset decay, x(0)=x0, x'(0)=v0, zero position / velocity / acceleration at T):
   the stance edge pose (first / last BAKED stance sample) decays into the raw swing; T = max(ramp, sqrt(5.8 offset / 120000 px/s^2)),
   never past the next edge of the same foot. Joint offsets clamped to the production range.
7. **Free feet**: IK lift above the ground line; body-low motions without a planted foot raise the root (next pass, <= 6 passes).
8. Adaptive refinement (same probe as v1) + bake of the leg tracks and root at `lock_fps`.

## What it does NOT do

* no smoothing of the whole animation; upper-body keys are authored (PCHIP) only;
* no contact interval shortened, no lock target moved, no threshold changed;
* no runtime IK: everything is baked into the canonical clip (no double correction; the runtime only keeps the blend-time ground correction).

## Measurements

* `audit_081.py` (same rule as F11/F12/F27) on v1 and v2; convergence at 1/240, 1/960, 1/3840 s (a position jump does not shrink with the step).
* `contacts.measure` (boot outline) for penetration / lock / world slide - never mixed with the ankle metric.
* Godot `run_football_tests_081.gd`: transitions with the EXCESS-step metric (blend step minus the larger step of the source alone and the
  destination alone, 4 points, 1/60 s).

## Known limits (see `review/module08_1/module08_1_report.md`)

Remaining F11/F12 boundaries are kick / take-off / slide releases where the authored swing leaves the planted pose with an acceleration above
the F11 rule (classes A and B); sprint keeps a loop-seam velocity above the F27 rule on the 1/30 s stencil (seam continuous at 1/120 s).
Three approaches were tried for contact continuity (spec 61): (1) continuous root + roll continuation + Cartesian / joint ramps,
(2) inertialization + edge key fit + acceleration profile, (3) global roll schedule (DP) - the result shipped combines them.
