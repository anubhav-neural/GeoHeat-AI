# Reproducibility

Use Python 3.12 and run the commands from the repository root. Run `make check` to execute lint, formatting, static types, configuration validation, and pytest with coverage. Run `geoheat smoke --code-revision "$(git rev-parse HEAD)"` from a clean revision to create a traceable synthetic run.

Dependency ranges live in `pyproject.toml`. For a research release, export the resolved environment with `python -m pip freeze`, record the Python patch version and OS, and archive them with the experiment. Record native library versions, geospatial transforms, product identifiers, and input hashes alongside the code revision. The smoke workflow uses deterministic fixtures. The configured seeds are available for future stochastic experiments.

The local JSON tracker records the full configuration, input data kinds and checksums, seed, package versions and checks. Store raw data and local credentials outside Git. Archive real inputs and run records according to source licenses and your research retention policy.

## Container builds behind a managed TLS proxy

If the container cannot verify the package registry's certificate, pass the trusted host CA bundle as a BuildKit secret. For a Debian-based host with the proxy CA installed in its system bundle, use these commands.

```bash
docker build --secret id=build_ca,src=/etc/ssl/certs/ca-certificates.crt -t geoheat-phase1 .
docker run --rm geoheat-phase1
```

Use your organization's trusted bundle if it lives elsewhere. The secret is available only during system and Python dependency installation.
