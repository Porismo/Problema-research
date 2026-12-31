# Problema Benchmarks & Research Archive

This standalone crate holds the coverage standard (`standard/`), the blind DeepMind Mathematics Dataset evaluation (`standard/outside/`), the solver-route timing harness (`reformulate`), and standalone Lean research/demo files (`lean/{Examples,Progress,Hardness,Impossibility}.lean`) separated from the published `problema` crate.

## Running

```sh
# Check the coverage register
cargo run -- measure --check

# Compare reformulation vs diagram routes
cargo run -- reformulate examples/reformulation/weighted.json --runs 3 --baseline

# Run coverage standard tests
cargo test
```
