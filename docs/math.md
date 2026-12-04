# Risk and optimization mathematics

## Gamma–Poisson shrinkage

For intersection/time-block count `Y_i`, assume `Y_i | λ_i ~ Poisson(E_i λ_i)`, where `E_i` is exposure (defaults to one observed period). Put a Gamma prior on the rate, `λ_i ~ Gamma(α, β)` using shape/rate parameterization. The posterior is `Gamma(α + Y_i, β + E_i)` and the posterior expected rate is `(α + Y_i)/(β + E_i)`. Hyperparameters are fit separately by time block using moment matching across observed location counts. This empirical Bayes estimate pulls sparse counts toward the block-wide mean.

The current pipeline uses severity-weighted counts as the observed values; these are a practical weighted-risk score and are not themselves literal Poisson event counts. The Gamma–Poisson interpretation is therefore an approximation to a weighted count process. Priors are fit from the available aggregated values, and all results should be read with that limitation in mind.

## Maximum coverage location problem

Let `a_ij = 1` when site `j` reaches demand point `i` within `T` minutes. Maximize `Σ_i w_i y_i`, subject to `y_i ≤ Σ_j a_ij x_j`, `Σ_j x_j = p`, with binary `x_j, y_i`. Demand weights are posterior severity-weighted rates when the full pipeline is run. Only `x_j` is declared integer: for binary `x` and `w_i ≥ 0`, the optimal `y_i` is `min(1, Σ_j a_ij x_j)`, which is 0 or 1, so relaxing `y_i ∈ [0, 1]` gives the same optimum with a much smaller branch-and-bound tree. The implementation reports the mixed integer incumbent and the continuous LP relaxation upper bound. The reported relative gap is `(LP bound − incumbent) / incumbent` (zero when the objective is zero), and each result records whether the solver proved optimality. If a solve reaches its time limit, the reported value is a bound relative to the incumbent, not a proven integer optimality gap.

The p-median helper minimizes weighted travel time with one assignment per demand location and assignments only to open sites. The shift MCLP jointly solves each time block and adds binary site-change indicators between adjacent blocks. The total indicator sum for each transition is limited to `2R`, where `R` is the configurable number of units that may relocate (one unit moving changes one old-site and one new-site binary). It reports the joint LP relaxation bound and integer gap.
