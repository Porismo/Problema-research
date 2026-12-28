# Problema research

The Collatz research made with [Problema](https://github.com/Porismo/Problema) up to commit [`a56b421`](https://github.com/Porismo/Problema/commit/a56b421549b10be60602967bdcd5591305f0f20d), kept apart from the engine.

This repository is a full copy of Problema at that commit, with its history. Every command, example and proof of the research still runs here. Problema goes on without it and keeps the question contract, the problem families and the general methods.

**What it does not show.** Nothing here proves the Collatz conjecture. The certificates are about descent, shared histories and classes of starting numbers. The guide says beside each result what stays open.

## What is only here

| Run | What it does |
| --- | --- |
| `problema collatz examples/collatz/start.json` | [Certify which classes descend](docs/guide.md#collatz-descent), turn the rest into new requests, or bound the exceptions |
| `problema dependencies examples/dependencies/binary.json` | [Reduce whole progressions to smaller starts](docs/guide.md#discovering-dependencies) |
| `problema history examples/history/tower.json` | [Design histories](docs/guide.md#design-a-history) and [pairs of histories](docs/guide.md#design-two-histories-together) with exact step budgets |
| `problema orbits examples/orbits/late.json` | [Build families with a late first descent](docs/guide.md#construct-a-family-with-a-late-first-descent) and [find the patterns that can repeat forever](docs/guide.md#which-patterns-can-repeat-forever) |
| `problema relate examples/relate/transfer.json` | [Give one history two first descent times](docs/guide.md#design-a-common-history-with-two-first-descent-times) |
| `problema compress examples/compression/collatz.json` | [Count the classes that survive to a given depth](docs/guide.md#counting-collatz-continuations) |

`orbits`, `relate` and `compress` are also in Problema, where they take only the general requests.

In Lean, 19 modules of [`Problema`](Problema) are only here: `Block`, `Collatz`, `Completion`, `Delayed`, `Dependency`, `Exclusion`, `Filters`, `Fork`, `Generalize`, `History`, `Links`, `Packed`, `Pages`, `PowerWindow`, `Precision`, `Prefix`, `Profile`, `Transport` and `Window`. `Orbit`, [`examples/Hardness.lean`](examples/Hardness.lean) and [`examples/Progress.lean`](examples/Progress.lean) say more here than in Problema.

## Install

You need Git, a C linker, [rustup](https://rustup.rs/) and [elan](https://github.com/leanprover/elan#installation). The checkout pins both toolchains.

```sh
git clone https://github.com/Porismo/Problema-research.git
cd Problema-research
lake build
cargo build --locked
export PATH="$PWD/target/debug:$PATH"
problema collatz examples/collatz/start.json
```

Run it from this checkout. The binary uses the Lean modules built in it. If you move the checkout, run `cargo clean -p problema` and build again.

## Use the theorems in Lean

Add this to the `lakefile.toml` of a project on [the same Lean version](lean-toolchain).

```toml
[[require]]
name = "problema"
git = "https://github.com/Porismo/Problema-research"
rev = "main"
```

`lake update` then pins the commit, and `import Problema.Collatz` or any other module works. Require this repository or Problema, not both, because each defines the `Problema` modules.

## What is a snapshot

The [coverage register](docs/coverage.md), the [coverage standard](standard/README.md) and the [outside test](standard/outside/README.md) describe Problema at `a56b421`. [CI](https://github.com/Porismo/Problema-research/actions/workflows/check.yml) still replays the register against this copy. [Problema has the current ones](https://github.com/Porismo/Problema/blob/main/docs/coverage.md). Later changes to the engine do not reach this copy by themselves.

## Help

Open an [issue here](https://github.com/Porismo/Problema-research/issues) about the research, and [one in Problema](https://github.com/Porismo/Problema/issues) about the engine or the problem families. The [contribution guide](CONTRIBUTING.md) lists the checks to run. [All documentation](docs/README.md) is that of Problema at `a56b421`.

## License

[MIT](LICENSE), as for Problema.
