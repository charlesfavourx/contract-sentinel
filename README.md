# Contract Sentinel

Catch API contract regressions before consumers discover them in production.

Contract Sentinel is a dependency-free Python CLI that compares two OpenAPI 3.0 JSON documents. It treats inputs and outputs differently: narrowing an input enum breaks callers, while widening an output enum can break consumers. Reports separate detected breaking changes from changes needing human review.

## Quick start

Requires Python 3.9 or newer. Run from this repository:

```sh
python -m contract_sentinel examples/before.json examples/after.json
python -m contract_sentinel examples/before.json examples/after.json --format markdown
python -m contract_sentinel examples/before.json examples/after.json --format json --fail-on review
```

Optional installation: `python -m pip install .` exposes `contract-sentinel`.

Exit codes: **0** passes the selected policy, **1** violates it, **2** indicates unreadable or unsupported input. `--fail-on none` generates a report without failing on findings.

## Supported analysis

- Removed operations and request media types
- Required parameters, inherited path parameters, operation overrides, and request bodies
- Recursive local JSON Pointer references with escaped pointer tokens
- Nested object and array schemas, input requirements, output guarantees
- Directional enum, nullability, and size/numeric constraint analysis
- Authentication, parameter serialization, status, composition, and format changes flagged for review
- Deterministic text, Markdown, and structured JSON reports

## Design

The engine resolves references within each document without fetching remote resources. A traversal guard terminates recursive schema comparisons. Each finding has a severity, stable rule code, operation/schema location, and explanation. The CLI separates policy exit status from report rendering, making it usable in CI or local migration reviews.

```python
from contract_sentinel import compare
for finding in compare(old_spec, new_spec):
    print(finding.to_dict())
```

## CI integration

```yaml
- run: python -m contract_sentinel api/baseline.json api/current.json --format markdown
```

The included workflow runs the test suite across Python 3.9, 3.12, and 3.13. To validate locally: `python -m unittest discover -s tests -v`.

## Scope and limitations

This is a new, experimental project. It has no established adoption or download metrics. It is a conservative review aid, not a complete OpenAPI validator or a proof of compatibility. Only OpenAPI 3.0.x JSON and local references are supported. YAML and OpenAPI 3.1 are not supported. Composition and several advanced schema keywords produce review findings when changed; the engine does not establish semantic equivalence. Unchanged advanced schemas, response headers, callbacks, links, server changes, discriminator mappings through references, read/write visibility, and some additional-property interactions are not fully analyzed. Validate specifications separately and review reports before release.

## Roadmap

- Broader semantic analysis for schema composition and read/write visibility
- Response header and security-scheme definition comparison
- Baseline policy files and justified suppressions
- SARIF output and richer migration guidance
- OpenAPI 3.1 support with a dedicated JSON Schema dialect layer

## Contributing

Open an issue with two minimal specifications, expected compatibility behavior, and the actual report. Contributions should include a regression test demonstrating caller or consumer impact. Run the test suite before opening a pull request.

## License

MIT. See LICENSE.
