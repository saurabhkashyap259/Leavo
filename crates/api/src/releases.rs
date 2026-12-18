//! The latest published release, for the daily update check (FR-052). One anonymous GET to the
//! GitHub releases API; nothing about the instance is sent. Never called when
//! `LEAVO_UPDATE_CHECK=false`.
use async_trait::async_trait;
use leavo_worker::jobs::update_check::ReleaseSource;

/// The upstream repository's GitHub releases endpoint. Builds from forks (such as a company's
/// own build) check upstream too, so they may report a version before the fork has built it.
pub const LATEST_RELEASE_URL: &str =
    "https://api.github.com/repos/saurabhkashyap259/Leavo/releases/latest";

pub struct GitHubReleases;

#[async_trait]
impl ReleaseSource for GitHubReleases {
    async fn latest_version(&self) -> Result<String, String> {
        let client = reqwest::Client::builder()
            .user_agent(concat!("leavo/", env!("CARGO_PKG_VERSION")))
            .timeout(std::time::Duration::from_secs(10))
            .build()
            .map_err(|e| e.to_string())?;
        let body: serde_json::Value = client
            .get(LATEST_RELEASE_URL)
            .header("Accept", "application/vnd.github+json")
            .send()
            .await
            .map_err(|e| e.to_string())?
            .error_for_status()
            .map_err(|e| e.to_string())?
            .json()
            .await
            .map_err(|e| e.to_string())?;
        body["tag_name"]
            .as_str()
            .map(|t| t.trim_start_matches('v').to_string())
            .ok_or_else(|| "release without a tag_name".to_string())
    }
}

#[cfg(test)]
mod tests {
    use super::LATEST_RELEASE_URL;

    #[test]
    fn latest_release_url_points_at_upstream() {
        // FR-007: instances (including the company fork's builds) check the real upstream
        // releases. Change together with UPSTREAM in the workflows if the main repository moves.
        assert_eq!(
            LATEST_RELEASE_URL,
            "https://api.github.com/repos/saurabhkashyap259/Leavo/releases/latest"
        );
    }
}
