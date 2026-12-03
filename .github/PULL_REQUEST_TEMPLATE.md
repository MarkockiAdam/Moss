## What this changes

<!-- What does this pull request do, and why? Link the issue it fixes, e.g. "Fixes #12". -->

## How it was tested

<!-- Steps you took, and screenshots for anything visible (light and dark). -->

## Checklist

- [ ] `scripts/check.sh` passes (tests and clippy with zero warnings)
- [ ] Tested with a temporary library (`QUIET_MD_HOME`), not my real notes
- [ ] For editing-engine changes: `FDL_FUZZ_SEEDS=2000 cargo test --release random_edits` passes
- [ ] For document-format changes: `crates/core/tests/fixtures/all-blocks.xml` still round-trips
- [ ] For changes shown in the guides: the English and Chinese guides are updated
- [ ] `CHANGELOG.md` has a line under Unreleased
