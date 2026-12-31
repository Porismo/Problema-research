#![forbid(unsafe_code)]
use anyhow::Result;
use clap::{Parser, Subcommand};
use problema::read;
use problema_benchmarks::standard::{self, Mode};
use std::path::PathBuf;
use std::process::ExitCode;

#[derive(Parser)]
#[command(
    version,
    about = "Replay Problema's coverage standard and solver-route benchmarks"
)]
struct Cli {
    #[command(subcommand)]
    command: Action,
}

#[derive(Subcommand)]
enum Action {
    /// Replay the coverage standard and check or publish the register.
    Measure {
        #[arg(long, group = "mode")]
        check: bool,
        #[arg(long, group = "mode")]
        write: bool,
        #[arg(long, group = "mode")]
        json: bool,
        #[arg(long)]
        summary: Option<PathBuf>,
    },
    /// Compare certified solution strategies. Include diagram search with --baseline.
    Reformulate {
        problem: PathBuf,
        #[arg(long, default_value_t = 1)]
        runs: usize,
        #[arg(long)]
        baseline: bool,
    },
}

fn run(command: Action) -> Result<()> {
    match command {
        Action::Measure {
            check,
            write,
            json,
            summary,
        } => {
            let mode = if check {
                Mode::Check
            } else if write {
                Mode::Write
            } else if json {
                Mode::Json
            } else {
                Mode::Show
            };
            standard::run(mode, summary.as_deref())?;
        }
        Action::Reformulate {
            problem,
            runs,
            baseline,
        } => {
            println!(
                "{}",
                problema_benchmarks::compare_routes(&read(problem)?, runs, baseline)?
            );
        }
    }
    Ok(())
}

fn main() -> ExitCode {
    let cli = match Cli::try_parse() {
        Ok(c) => c,
        Err(e) => {
            let _ = e.print();
            return if e.use_stderr() {
                ExitCode::FAILURE
            } else {
                ExitCode::SUCCESS
            };
        }
    };
    match run(cli.command) {
        Ok(()) => ExitCode::SUCCESS,
        Err(e) => {
            eprintln!("benchmark failed: {e:#}");
            ExitCode::FAILURE
        }
    }
}
