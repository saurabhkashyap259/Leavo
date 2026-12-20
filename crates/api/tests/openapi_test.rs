//! T049 — the committed OpenAPI document matches the code (drift check, FR-050).
use leavo_api::openapi::openapi_yaml;

const COMMITTED: &str = "../../specs/001-leave-management-v1/contracts/openapi.yaml";

#[test]
fn generated_document_describes_the_api() {
    let yaml = openapi_yaml();
    assert!(yaml.contains("openapi: 3.1"));
    assert!(yaml.contains("/api/v1/me"));
    assert!(yaml.contains("Leavo API"));
}

/// `info.version` is the crate version, which every release PR bumps. The drift check is about
/// the API itself, so that one line is left out of the comparison.
fn without_info_version(doc: &str) -> String {
    doc.lines()
        .map(|l| {
            if l.starts_with("  version: ") {
                "  version: <release>"
            } else {
                l
            }
        })
        .collect::<Vec<_>>()
        .join("\n")
}

#[test]
fn committed_document_is_up_to_date() {
    let path = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join(COMMITTED);
    let committed = std::fs::read_to_string(&path).unwrap_or_default();
    assert_eq!(
        without_info_version(&committed),
        without_info_version(&openapi_yaml()),
        "contracts/openapi.yaml is stale; run `cargo run -p leavo-api -- openapi --write`"
    );
}

#[test]
fn only_the_info_version_is_ignored() {
    let doc = "openapi: 3.1.0\ninfo:\n  title: Leavo API\n  version: 0.1.0\npaths: {}";
    let bumped = doc.replace("  version: 0.1.0", "  version: 0.1.1");
    assert_eq!(without_info_version(doc), without_info_version(&bumped));
    // A nested `version:` (a schema property) is still compared.
    let nested = "components:\n    version:\n      type: string";
    assert_ne!(
        without_info_version(nested),
        without_info_version(&nested.replace("type: string", "type: integer"))
    );
    // Neither is the rest of the document.
    assert_ne!(
        without_info_version(doc),
        without_info_version(&doc.replace("Leavo API", "X"))
    );
}
