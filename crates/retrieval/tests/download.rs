use skylog_retrieve::download;
use std::net::SocketAddr;
use std::path::Path;
use tokio::io::{AsyncReadExt, AsyncWriteExt};
use tokio::net::TcpListener;

async fn mock_server(
    status: u16,
    body: &'static [u8],
    declared: usize,
    count: usize,
) -> (String, tokio::task::JoinHandle<()>) {
    let listener = TcpListener::bind(("127.0.0.1", 0)).await.unwrap();
    let addr: SocketAddr = listener.local_addr().unwrap();
    let task = tokio::spawn(async move {
        for _ in 0..count {
            let (mut socket, _) = listener.accept().await.unwrap();
            let mut request = [0u8; 1024];
            let _ = socket.read(&mut request).await.unwrap();
            let reason = if status == 200 { "OK" } else { "ERROR" };
            let header = format!(
                "HTTP/1.1 {status} {reason}\r\nContent-Length: {declared}\r\nConnection: close\r\n\r\n"
            );
            socket.write_all(header.as_bytes()).await.unwrap();
            socket.write_all(body).await.unwrap();
        }
    });
    (format!("http://{addr}/data"), task)
}

async fn entries(path: &Path) -> Vec<std::path::PathBuf> {
    let mut result = Vec::new();
    if let Ok(mut dir) = tokio::fs::read_dir(path).await {
        while let Ok(Some(entry)) = dir.next_entry().await {
            result.push(entry.path());
        }
    }
    result
}

#[tokio::test]
async fn rejects_size_above_bound_without_request() {
    let client = reqwest::Client::new();
    let root = tempfile::tempdir().unwrap();
    let error = download(&client, "http://127.0.0.1:1/unused", root.path(), 4, 3)
        .await
        .unwrap_err();
    assert!(error.to_string().contains("exceeds maximum"));
}

#[tokio::test]
async fn rejects_wrong_content_length() {
    let (url, server) = mock_server(200, b"abc", 2, 1).await;
    let root = tempfile::tempdir().unwrap();
    let error = download(&reqwest::Client::new(), &url, root.path(), 3, 3)
        .await
        .unwrap_err();
    assert!(error.to_string().contains("content length"));
    server.await.unwrap();
    assert!(entries(&root.path().join("sha256")).await.is_empty());
}

#[tokio::test]
async fn rejects_error_status() {
    let (url, server) = mock_server(500, b"nope", 4, 1).await;
    let root = tempfile::tempdir().unwrap();
    assert!(download(&reqwest::Client::new(), &url, root.path(), 4, 4)
        .await
        .is_err());
    server.await.unwrap();
    assert!(entries(&root.path().join("sha256")).await.is_empty());
}

#[tokio::test]
async fn downloads_concurrently_and_preserves_cache_integrity() {
    let (url, server) = mock_server(200, b"abc", 3, 2).await;
    let root = tempfile::tempdir().unwrap();
    let client = reqwest::Client::new();
    let (first, second) = tokio::join!(
        download(&client, &url, root.path(), 3, 3),
        download(&client, &url, root.path(), 3, 3),
    );
    let expected = "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad";
    assert_eq!(first.unwrap(), expected);
    assert_eq!(second.unwrap(), expected);
    server.await.unwrap();
    let cached = root.path().join("sha256").join(expected);
    assert_eq!(tokio::fs::read(cached).await.unwrap(), b"abc");
}

#[tokio::test]
async fn failed_download_leaves_no_temp_file() {
    let body: &'static [u8] = b"abcdef";
    let (url, server) = mock_server(200, body, body.len(), 1).await;
    let root = tempfile::tempdir().unwrap();
    assert!(download(&reqwest::Client::new(), &url, root.path(), 3, 3)
        .await
        .is_err());
    server.await.unwrap();
    assert!(entries(&root.path().join("sha256")).await.is_empty());
}
