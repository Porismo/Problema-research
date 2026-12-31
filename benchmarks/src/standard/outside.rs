//! Questions from a problem set that nobody here wrote. See standard/outside.
//! Both tests read `stated.jsonl` in the folder named by OUTSIDE. They record
//! every result and judge none, so a published answer cannot influence them.
use super::*;
use crate::model::Model;
use std::path::PathBuf;
use std::sync::Mutex;

type Row = (String, V);
type Results = Vec<(usize, V)>;
type Group = (Vec<usize>, Vec<verify::Case>);

fn folder() -> Result<PathBuf> {
    Ok(std::env::var_os("OUTSIDE")
        .context("set OUTSIDE to the folder of stated.jsonl")?
        .into())
}

/// The questions that could be stated, with their identifiers.
fn rows() -> Result<Vec<Row>> {
    let mut out = vec![];
    for line in fs::read_to_string(folder()?.join("stated.jsonl"))?.lines() {
        let mut item = wire::decode(line)?;
        if let Some(problem) = item.as_object_mut().and_then(|o| o.remove("problem")) {
            out.push((string(&item["id"])?.into(), problem));
        }
    }
    Ok(out)
}

/// Write one line for each question.
fn record(name: &str, rows: &[Row], mut results: Results) -> Result<()> {
    results.sort_unstable_by_key(|(i, _)| *i);
    ensure!(results.len() == rows.len(), "incomplete run");
    let mut text = String::new();
    for ((_, result), (id, _)) in results.iter().zip(rows) {
        text += &format!("{}\n", j!({"id":id,"result":result}));
    }
    Ok(fs::write(folder()?.join(name), text)?)
}

/// Three threads share the items, so that a laptop stays usable meanwhile.
/// Each thread makes its own worker.
fn share<T: Send, R: Send, W: FnMut(T) -> R>(
    items: Vec<T>,
    worker: impl Fn() -> Result<W> + Sync,
) -> Result<Vec<R>> {
    let queue = Mutex::new(items.into_iter());
    let run = || -> Result<Vec<R>> {
        let next = || queue.lock().unwrap().next();
        Ok(std::iter::from_fn(next).map(worker()?).collect())
    };
    let done = std::thread::scope(|scope| {
        let threads = [(); 3].map(|()| scope.spawn(run));
        collect(threads.map(|t| t.join().expect("worker panicked")))
    })?;
    Ok(done.into_iter().flatten().collect())
}

fn failure(stage: &str, error: &anyhow::Error) -> V {
    // Lean names its temporary file and prints its report. Keep the reason.
    let text = format!("{error:#}");
    j!({stage: text.lines().next().unwrap_or_default().chars().take(300).collect::<String>()})
}

fn prepare(i: usize, problem: &V) -> Result<(verify::Case, usize)> {
    external(problem)?;
    let model = Model::new(problem, false)?;
    let candidate = generate::candidate(problem, &model)?;
    let volume = model.size();
    let case = verify::prepare_model(problem, model, candidate, Judgment::All, i)?;
    Ok((case, volume))
}

/// Groups of the size that coverage uses.
fn groups(cases: Vec<(usize, verify::Case, usize)>) -> Vec<Group> {
    let mut out: Vec<Group> = vec![];
    let (mut states, mut bytes) = (0, 0);
    for (i, case, volume) in cases {
        let size = case.code.len();
        let full = |g: &Group| limits::flush(g.0.len(), states, volume);
        if out.last().is_none_or(full) || bytes + size > 128 * 1024 {
            out.push((vec![], vec![]));
            (states, bytes) = (0, 0);
        }
        states += volume;
        bytes += size;
        let (indices, group) = out.last_mut().unwrap();
        indices.push(i);
        group.push(case);
    }
    out
}

/// The results of a group, or the group again with the reason of its failure.
fn replay((indices, mut cases): Group) -> std::result::Result<Results, (Group, V)> {
    match verify::release(&mut cases, Check::default()) {
        Ok(done) => Ok(indices
            .into_iter()
            .zip(done)
            .map(|(i, o)| {
                let covered = o.certificate["coverage"]["status"].clone();
                let key = if o.refuted() { "refutation" } else { "answer" };
                (i, j!({key:o.certificate[key],"coverage":covered}))
            })
            .collect()),
        Err(error) => Err(((indices, cases), failure("unverified", &error))),
    }
}

#[test]
#[ignore = "needs OUTSIDE, the folder of stated.jsonl"]
fn certifies_outside_questions() -> Result<()> {
    let rows = rows()?;
    let (mut results, mut cases) = (vec![], vec![]);
    let items = rows.iter().enumerate().collect();
    for (i, case) in share(items, || {
        Ok(|(i, (_, p)): (usize, &Row)| (i, prepare(i, p)))
    })? {
        match case {
            Ok((case, volume)) => cases.push((i, case, volume)),
            Err(error) => results.push((i, failure("declined", &error))),
        }
    }
    cases.sort_unstable_by_key(|(i, ..)| *i);
    let mut single: Vec<Group> = vec![];
    for done in share(groups(cases), || Ok(replay))? {
        match done {
            Ok(done) => results.extend(done),
            // A group fails as a whole. Replay its cases one by one.
            Err(((indices, cases), _)) => {
                let pairs = indices.into_iter().zip(cases);
                single.extend(pairs.map(|(i, case)| (vec![i], vec![case])));
            }
        }
    }
    for done in share(single, || Ok(replay))? {
        match done {
            Ok(done) => results.extend(done),
            Err(((indices, _), reason)) => results.push((indices[0], reason)),
        }
    }
    record("certified.jsonl", &rows, results)
}
