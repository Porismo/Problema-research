//! Coverage standard, DeepMind outside benchmark harness, and solver-route
//! benchmarking moved out of the core `problema` crate.
#![forbid(unsafe_code)]

use anyhow::{Context, Result, ensure};
use serde_json::{Value as V, json as j};
use std::collections::{BTreeMap as Map, BTreeSet as Set};
use std::path::Path;
use std::time::Instant;

use num_traits::Signed;
use problema::family;
use problema::fragments;
use problema::generate;
use problema::limits;
use problema::logic;
use problema::model;
use problema::replay;
use problema::verify::{self, Check, Judgment, Outcome};
use problema::wire;
use problema::wire::*;

pub mod standard;

#[derive(Clone, Copy)]
enum Route {
    Arithmetic(usize),
    Diagram,
}

fn trial(p: &V, route: Route) -> Result<V> {
    external(p)?;
    model::Model::new(p, false)?;
    match route {
        Route::Arithmetic(i) => Ok(logic::sets::reform::candidates(p)?
            .get(i)
            .context("missing strategy")?
            .bundle(p)),
        Route::Diagram => logic::propose_diagram(p),
    }
}

fn median(ns: &[u64]) -> u64 {
    let mut sorted = ns.to_vec();
    sorted.sort_unstable();
    sorted[sorted.len() / 2]
}

/// Benchmark verified routes for the same public question. Proof rejection always
/// aborts. Only a documented search limit can yield a declined baseline.
pub fn compare_routes(p: &V, runs: usize, baseline: bool) -> Result<V> {
    ensure!(matches!(runs, 1 | 3 | 5 | 7), "runs must be 1, 3, 5 or 7");
    external(p)?;
    model::Model::new(p, false)?;
    ensure!(
        has(p, "sets"),
        "reformulate reads counting questions about \"sets\""
    );
    let layout = logic::sets::Layout::new(p)?;
    let plans = logic::sets::reform::candidates(p)?;
    ensure!(!plans.is_empty(), "no specialized counting route");
    let mut routes: Vec<_> = (0..plans.len()).map(Route::Arithmetic).collect();
    if baseline {
        routes.push(Route::Diagram);
    }
    let mut reports = vec![];
    let mut answer = None;
    let mut winner = None;
    let mut certificate = V::Null;
    'route: for route in routes {
        let mut totals = vec![];
        let mut search = vec![];
        let mut saved = None;
        for _ in 0..runs {
            let t = Instant::now();
            let b = match trial(p, route) {
                Ok(b) => b,
                Err(e) if matches!(route, Route::Diagram) && e.is::<logic::DiagramLimit>() => {
                    reports.push(j!({"route":"diagram","declined":e.to_string()}));
                    continue 'route;
                }
                Err(e) => return Err(e),
            };
            search.push(t.elapsed().as_nanos() as u64);
            let result = verify::verify(p, &b, Check::default())?;
            totals.push(t.elapsed().as_nanos() as u64);
            let c = &result.certificate;
            let outcome = if result.refuted() {
                j!(["refuted"])
            } else {
                ensure!(has(c, "answer"), "no verified answer");
                match string(&p["ask"])? {
                    "all" | "one" => j!(["solved"]),
                    "min" | "max" => layout.observe(p, &c["answer"])?["cost"].clone(),
                    _ => c["answer"].clone(),
                }
            };
            ensure!(
                answer.get_or_insert(outcome.clone()) == &outcome,
                "verified outcomes disagree"
            );
            ensure!(
                saved.get_or_insert(c.clone()) == c,
                "certificate changed between runs"
            );
        }
        let c = saved.context("missing result")?;
        let source = verify::prepare(p, c.clone(), Judgment::All, 0)?;
        let name = match route {
            Route::Arithmetic(i) => j!(plans[i].steps),
            Route::Diagram => j!("diagram"),
        };
        let total = median(&totals);
        if winner.is_none_or(|v| total < v) {
            winner = Some(total);
            certificate = c.clone();
        }
        let mut report = j!({
            "route": name,
            "certificate_bytes": serde_json::to_vec(&c)?.len(),
            "lean_bytes": replay::HEADER.len() + source.code.len(),
            "proposal_ns": search,
            "total_ns": totals,
            "median_total_ns": total
        });
        if let Route::Arithmetic(i) = route {
            report["formula"] = plans[i].formula.clone();
            report["reduced"] = plans[i].normal.clone();
        }
        reports.push(report);
    }
    Ok(j!({"runs": runs, "routes": reports, "fastest": certificate}))
}
