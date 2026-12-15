use anyhow::{bail, Context, Result};
use sha2::{Digest, Sha256};
use std::path::{Path, PathBuf};
use tempfile::NamedTempFile;
use tokio::io::{AsyncReadExt, AsyncWriteExt};

const BUFFER_SIZE: usize = 64 * 1024;

fn hex_digest(bytes: impl AsRef<[u8]>) -> String {
    const HEX: &[u8; 16] = b"0123456789abcdef";
    bytes
        .as_ref()
        .iter()
        .flat_map(|b| {
            [
                HEX[(b >> 4) as usize] as char,
                HEX[(b & 0x0f) as usize] as char,
            ]
        })
        .collect()
}

async fn digest_file(path: &Path) -> Result<(String, u64)> {
    let mut file = tokio::fs::File::open(path)
        .await
        .with_context(|| format!("opening {}", path.display()))?;
    let mut hasher = Sha256::new();
    let mut buf = vec![0u8; BUFFER_SIZE];
    let mut len = 0u64;
    loop {
        let n = file.read(&mut buf).await?;
        if n == 0 {
            break;
        }
        hasher.update(&buf[..n]);
        len += n as u64;
    }
    Ok((hex_digest(hasher.finalize()), len))
}

/// Stream `url` into the content-addressed cache at `root/sha256`.
pub async fn download(
    client: &reqwest::Client,
    url: &str,
    root: &Path,
    size: u64,
    max: u64,
) -> Result<String> {
    if size > max {
        bail!("requested size {size} exceeds maximum {max}");
    }

    let cache = root.join("sha256");
    tokio::fs::create_dir_all(&cache).await?;
    let response = client.get(url).send().await?.error_for_status()?;
    if let Some(length) = response.content_length() {
        if length != size {
            bail!("content length {length} does not match expected size {size}");
        }
        if length > max {
            bail!("content length {length} exceeds maximum {max}");
        }
    }

    let temporary = NamedTempFile::new_in(&cache)?.into_temp_path();
    let file = tokio::fs::File::create(&temporary).await?;
    let mut file = tokio::io::BufWriter::with_capacity(256 * 1024, file);
    let mut hasher = Sha256::new();
    let mut written = 0u64;
    let mut body = response;
    while let Some(chunk) = body.chunk().await? {
        let chunk_len = chunk.len() as u64;
        written = written
            .checked_add(chunk_len)
            .context("download length overflow")?;
        if written > size || written > max {
            bail!("download exceeds expected or maximum size");
        }
        file.write_all(&chunk).await?;
        hasher.update(&chunk);
    }
    file.flush().await?;
    drop(file);
    if written != size {
        bail!("downloaded {written} bytes, expected {size}");
    }

    let digest = hex_digest(hasher.finalize());
    let destination: PathBuf = cache.join(&digest);
    if tokio::fs::try_exists(&destination).await? {
        let (existing_digest, existing_size) = digest_file(&destination).await?;
        if existing_size == size && existing_digest == digest {
            return Ok(digest);
        }
        bail!("existing cache entry failed integrity check");
    }
    tokio::fs::rename(&temporary, &destination).await?;
    Ok(digest)
}

#[cfg(test)]
mod tests {
    use super::digest_file;
    use tokio::io::AsyncWriteExt;

    #[tokio::test]
    async fn digest_file_returns_lowercase_sha256_and_size() {
        let dir = tempfile::tempdir().unwrap();
        let path = dir.path().join("data");
        let mut file = tokio::fs::File::create(&path).await.unwrap();
        file.write_all(b"abc").await.unwrap();
        drop(file);
        let (digest, size) = digest_file(&path).await.unwrap();
        assert_eq!(
            digest,
            "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
        );
        assert_eq!(size, 3);
    }
}
