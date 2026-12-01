# Security policy

The security reporting policy applies to the latest published release. Submit suspected vulnerabilities privately through [GitHub Security Advisories](https://github.com/jsabak/mutant/security/advisories/new). Include the MUTANT version, affected platform, observed impact and a minimal reproduction with synthetic data. Keep credentials, private payloads and exploit details out of public issues.

Use authorized test environments and trusted projects. MUTANT executes the project's Gauge steps and Playwright code and requires a separate isolation boundary for untrusted projects. See the [threat model](docs/THREAT_MODEL.md).
