//! CLI boundary: the trusted queue supplies product IDs, never arbitrary remote URLs.
use anyhow::{ensure, Result};
use skylog_retrieve::download;
use std::{env, path::PathBuf, time::Duration};
use tokio::task::JoinSet;

const MAST: &str = "https://mast.stsci.edu/search/roman_wfi/api/v0.1/retrieve_product";
const MAX: u64 = 32 * 1024 * 1024;

fn product_url(uri: &str) -> Result<String> {
    let (dataset, name) = uri
        .split_once('/')
        .ok_or_else(|| anyhow::anyhow!("invalid identifier"))?;
    ensure!(
        !dataset.is_empty()
            && dataset
                .bytes()
                .all(|b| b.is_ascii_alphanumeric() || b == b'_')
    );
    ensure!(name == format!("{dataset}_cat.parquet"));
    Ok(reqwest::Url::parse_with_params(MAST, &[("product_name", uri)])?.into())
}

#[tokio::main(worker_threads = 4)]
async fn main() -> Result<()> {
    let args: Vec<_> = env::args().collect();
    let bench = args.get(1).map(String::as_str) == Some("bench");
    let (root, parallel, jobs) = if bench {
        ensure!(args.len() == 7, "bench URL ROOT SIZE COUNT CONCURRENCY");
        let url = reqwest::Url::parse(&args[2])?;
        ensure!(url.scheme() == "http" && url.host_str() == Some("127.0.0.1"));
        let count: usize = args[5].parse()?;
        ensure!((1..=100).contains(&count));
        (
            PathBuf::from(&args[3]),
            args[6].parse::<usize>()?,
            vec![(url.to_string(), args[4].parse::<u64>()?); count],
        )
    } else {
        ensure!(
            args.len() >= 5 && args.len() <= 19 && args.len() % 2 == 1 && args[1] == "fetch",
            "fetch ROOT URI SIZE [URI SIZE ...]"
        );
        let jobs = args[3..]
            .as_chunks::<2>()
            .0
            .iter()
            .map(|pair| Ok((product_url(&pair[0])?, pair[1].parse::<u64>()?)))
            .collect::<Result<Vec<_>>>()?;
        (PathBuf::from(&args[2]), jobs.len(), jobs)
    };
    ensure!((1..=8).contains(&parallel) && jobs.iter().all(|(_, n)| (1..=MAX).contains(n)));
    let redirects = if bench {
        reqwest::redirect::Policy::none()
    } else {
        reqwest::redirect::Policy::limited(5)
    };
    let client = reqwest::Client::builder()
        .https_only(!bench)
        .redirect(redirects)
        .timeout(Duration::from_secs(90))
        .build()?;
    let mut tasks = JoinSet::new();
    let mut outputs = vec![String::new(); jobs.len()];
    for (index, (url, size)) in jobs.into_iter().enumerate() {
        let (client, root) = (client.clone(), root.clone());
        tasks.spawn(async move { (index, download(&client, &url, &root, size, MAX).await) });
        if tasks.len() >= parallel {
            let (i, result) = tasks.join_next().await.unwrap()?;
            outputs[i] = result.unwrap_or_else(|_| "ERROR".into());
        }
    }
    while let Some(result) = tasks.join_next().await {
        let (i, value) = result?;
        outputs[i] = value.unwrap_or_else(|_| "ERROR".into());
    }
    for digest in &outputs {
        println!("{digest}");
    }
    ensure!(
        !bench || !outputs.iter().any(|s| s == "ERROR"),
        "benchmark transfer failed"
    );
    Ok(())
}

#[test]
fn only_catalog_ids() {
    assert!(product_url("r1/r1_cat.parquet").is_ok());
    assert!(product_url("r1/r2_cat.parquet").is_err());
    assert!(product_url("../x").is_err());
}
