"""The GCVE vulnerability feed (see :mod:`managers.gcve_manager`).

- :mod:`.normalize` - one flat shape for the CVE 5, OSV and GNA records a GCVE instance serves
- :mod:`.client` - the HTTP client of the Vulnerability-Lookup API
- :mod:`.sync` - incremental pulls, merging records into vulnerabilities, retention
- :mod:`.detail` - the detail view and its lazily loaded, Redis-cached parts
"""
