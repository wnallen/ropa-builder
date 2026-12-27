# dpia-generator manifest snapshot

Builder manifests copied verbatim from `wnallen/dpia-generator`
`tests/fixtures/` at commit `b0eee08` (v5.0.0). Each one is accepted by that
repo's `scripts/build_dpia.js`, so `import_dpia.py` must import each one too:
`run_regression.py` (`run_dpia_contract`) asserts that on every run, with no
dependency on the other repo.

When a dpia-generator checkout is available (`DPIA_GENERATOR_DIR`, or a
sibling `../dpia-generator` with `node_modules` installed), the suite also runs
a live parity check against that repo's current fixtures and builder.

To refresh: copy in every fixture the current builder accepts and update the
commit above.
