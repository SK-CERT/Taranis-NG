<!-- use full external links because this file is also published on Docker Hub -->

# Deploying Taranis NG with Docker

This is the canonical Docker installation guide for Taranis NG.

## Install and complete the first workflow

Follow this section from top to bottom. Installation is complete only after the
final product preview succeeds.

### Requirements

- Docker Engine with the Docker Compose v2 plugin (`docker compose`), or
  Docker Desktop on Windows and macOS
- Building images locally requires Docker Engine **≥27.4+** with BuildKit **≥0.17+**
  (or a Docker Desktop release with an equivalent builder). Older builders can
  silently produce incorrect permissions for symbolic `COPY --chmod` modes.
- at least 2 GB RAM, 2 CPU cores, and 5 GB free disk space
- at least 20 GB free disk space when building the images locally

### 1. Clone and prepare the configuration

```bash
git clone https://github.com/SK-CERT/Taranis-NG.git
cd Taranis-NG

cp docker/.env.example docker/.env
cp docker/secrets/postgres_password.txt.example docker/secrets/postgres_password.txt
cp docker/secrets/jwt_secret_key.txt.example docker/secrets/jwt_secret_key.txt
cp docker/secrets/api_key.txt.example docker/secrets/api_key.txt
cp docker/secrets/secrets_encryption_key.txt.example docker/secrets/secrets_encryption_key.txt
```

Replace every example secret with an independently generated value. These
files configure PostgreSQL, JWT signing, the shared key used between Core
and the satellite services, and the encryption key for auth provider secrets
and TOTP seeds stored in the database. They do not set the passwords of
Taranis NG user accounts.

Edit `docker/.env` if you want to change the hostname, ports, timezone, or image
tag. Keep local changes in this gitignored file or in
`docker/docker-compose.override.yml`; do not edit the tracked Compose file.

### 2. Start Taranis NG

Enter the Compose directory:

```bash
cd docker
```

Use published images when the configured release tag is available:

```bash
docker compose pull
docker compose up -d --no-build
```

If that tag is not available, build the checked-out source instead:

```bash
TARANIS_NG_TAG=build docker compose up -d --build
```

Always run Compose from the `docker/` directory. Compose automatically loads
`docker-compose.override.yml` when that local file exists. If you use explicit
`-f` arguments, include every required main and override file.

### Web interfaces

The Compose stack serves the GUI (service `gui`) at `/`. Traefik routes
`/api/` and `/sse` to Core and everything else to the GUI.

### 3. Open the application and secure the accounts

Open [https://localhost:4443/](https://localhost:4443/) unless you changed the
hostname or port.

The local accounts login method starts with `admin` / `admin` and
`user` / `user`. Sign in locally, change **both** passwords immediately, then
verify that the old passwords no longer work. Use `user` for normal work and
reserve `admin` for configuration.

Changing the Docker secret files does not change these database-stored account
passwords.

### 4. Confirm the included services

The Compose stack automatically registers its collector, bot, presenter, and
publisher and discovers their capabilities. Open their node pages and confirm
that all four appear. Existing nodes and their operator-selected names and
descriptions are preserved during upgrades.

### 5. Check the supplied workflows

Open these administration pages:

- **Configuration → Attributes**
- **Configuration → Report Types**
- **Configuration → Product Formats**

The installation automatically supplies 26 attributes/data types, ten report
types in total, and these four distribution product formats:

- `Weekly Bulletin`
- `OSINT Weekly Report`
- `Disinformation`
- `Offensive Content`

For the first workflow below, confirm that `News by Sector` and
`Weekly Bulletin` are available and that the product format is bound to the HTML
presenter and `/app/templates/weekly.html`.

### 6. Import a small source set

The repository contains an optional source catalog. For the first evaluation,
import one or both bounded definitions below rather than the aggregate catalog:

- `resources/osint/distros/ubuntu_rss.json` — Ubuntu Security Notices
- `resources/osint/software/microsoft_rss.json` — MSRC Security Update Guide

Both definitions limit a collection pass to ten links.

In **Configuration → OSINT Sources**, select **Import**, choose the included
collector node, upload one JSON file, and confirm the imported source. Repeat
for the second file if desired.

Do not import `all.json` for the first evaluation. Deleting a source can leave
previously collected news without its original source relation, so do not use
source deletion as a demo-reset mechanism.

Wait for a collection pass, then open **Assess** and confirm that collected news
appears. If it does not, inspect the collector node's capabilities and the
source's last collection status before proceeding.

### 7. Create and preview the first product

Use the normal `user` account for this workflow:

1. In **Assess**, select a collected news item and create a report item of type
   `News by Sector`.
2. Supply its sector, date, headline, and article fields, then save it.
3. Open **Publish**, create a product of type `Weekly Bulletin`, and add the
   report item.
4. Select **Preview**.

The preview should open as HTML without presenter warnings. Previewing verifies
the complete chain from collected news through report data and product format to
the bundled presenter template. It does not send the product to an external
publisher.

### 8. Confirm completion

The evaluation installation is complete when all of these are true:

- the published images were pulled, or every application image was built;
- both application-account passwords were changed and the old passwords fail;
- collector, bot, presenter, and publisher capabilities are visible;
- the official report and product formats required above exist;
- at least one bounded source collected news;
- a `News by Sector` report item was saved; and
- a `Weekly Bulletin` product preview rendered successfully.

Large enrichment dictionaries and a real external publisher destination are
optional and are not required for this completion check. The separate
configuration how-to is reference material for later customization, not a
continuation of installation.

## Optional data and external publication

The first-workflow completion check does not require large enrichment downloads
or a real publication destination:

- Configure and populate a stop-word list for the language of collected
  content before evaluating tag-cloud quality. The source checkout includes
  GUI-importable language files under `resources/wordlists/`. From the
  `docker/` directory, find them under `../resources/wordlists/`. They are
  operator-side CSV resources and do not belong in a container path such as
  `/app`.
- Import CVE, CWE, and CPE dictionaries when the related analysis fields are
  needed; they can be large and are maintained separately from the application
  schema.
- A publisher capability and a publishing channel are not the same as a working
  destination. Supply real endpoints and credentials deliberately, and test
  external side effects only when the destination is intended to receive data.

## Local TLS and custom ports

### Trusted production or managed LAN

Use a certificate trusted by every client. Keep HTTPS redirection and HSTS
enabled. Custom certificates placed in `docker/tls` must cover
`TARANIS_NG_HOSTNAME`.

### Local evaluation with an untrusted certificate

The current GUI sends a one-year HSTS header. If a browser rejects an untrusted
local certificate, add this local-only override to
`docker/docker-compose.override.yml`, adapting the ports as needed:

```yaml
services:
  traefik:
    ports: !override
      - "127.0.0.1:8080:80"
      - "127.0.0.1:4443:443"
      - "127.0.0.1:4443:443/udp"
      - "127.0.0.1:8081:9090"
  gui:
    labels:
      traefik.http.middlewares.local-disable-hsts.headers.customresponseheaders.Strict-Transport-Security: "max-age=0"
      traefik.http.routers.taranis-gui-443.middlewares: "local-disable-hsts"
```

Keep `TARANIS_NG_HOSTNAME`, `TARANIS_NG_HTTPS_PORT`, and
`TARANIS_NG_HTTPS_URI` in `.env` consistent with the chosen URL. Check the
effective bindings with `docker compose config`, then recreate the affected
services:

```bash
docker compose up -d traefik gui
```

The `!override` tag prevents the original public bindings from being merged
with the local-only bindings. Do not expose this evaluation mode publicly. A
browser that already cached the old HSTS policy may also require removal of its
stored domain-security entry.

## Enabling ACME for automatic HTTPS certificates

Taranis NG gets certificates from any ACME certificate authority. This requires your instance to be publicly accessible on the internet, with port 80 open for the HTTP-01 challenge.

**Step 1:** Copy the CA templates and uncomment the block for the authority you use:

```bash
cd docker
cp acme.env.example acme.env
```

`acme.env` is gitignored, so the account e-mail and any EAB credentials stay out of git. Each block defines one *resolver*; the name is yours to choose and is what everything else refers to. Several may be defined at once.

**Step 2:** Set `TRAEFIK_CERT_RESOLVER` in `docker/.env` to that name, e.g. `letsencrypt`. That one variable puts the resolver on every router: the main hostname (GUI, API, SSE) and each public web. A public web can use a different one — set *ACME certificate resolver* in its dialog under *Configuration → Public Web*.

**Step 3:** Recreate Traefik — this is static configuration, read once at startup:

```bash
docker compose up -d traefik
```

Check it worked in the GUI, under *Configuration → Application Settings → Routing & TLS*: the certificate panel lists every hostname with the certificate actually being served, its issuer and expiry. `docker compose logs traefik | grep -i "certificate resolver"` should also be silent — "Router uses a nonexistent certificate resolver" means `TRAEFIK_CERT_RESOLVER` names a resolver `acme.env` does not define.

**Choosing a CA:**
- **Let's Encrypt** needs no External Account Binding and validates any domain that passes the challenge. Test against its staging server first — untrusted certificates, but forgiving rate limits
- **Other CAs** need their own directory URL, and most commercial ones need External Account Binding credentials from your account. Many also expect the domain to be authorised on the account beforehand — such a CA rejects the order outright rather than failing the challenge, and the Traefik log carries the CA's own message

**Changing CA:** add a **new resolver** under a new name and point `TRAEFIK_CERT_RESOLVER` at it. Do not repoint an existing resolver — an ACME account is bound to the CA that registered it, so the stored account would be meaningless to the new CA. A new name gets its own account, leaves the previous certificates in `acme.json` untouched, and is undone by putting the variable back.

**Important notes:**
- **Do not create a `docker/traefik/traefik.yml`.** Traefik takes its static configuration from exactly one source, in the order file → command-line flags → environment variables, and whichever wins makes the others invisible without any warning. Only `traefik/dynamic/` is mounted, so the `TRAEFIK_*` variables are the single source. A static config file would silently disable all of them, and the first symptom is every router serving the self-signed certificate
- The non-secret Traefik settings — entrypoints, providers, logging, dashboard — live in `docker-compose.yml`, so upgrades reach your deployment on a pull
- Changes only take effect at the **next** issuance. Traefik does not re-issue a hostname that already holds a valid certificate — neither for a new `keyType` nor for a switch to a different resolver — it logs `No ACME certificate generation required for domains`. The renewal date in the certificate panel is when a change lands; to force it sooner, remove that domain's entry from `acme.json` in the `acme_storage` volume and recreate Traefik
- Ensure `TARANIS_NG_HOSTNAME` is publicly reachable and ports 80/443 are open. Each public web needs its own DNS record pointing here
- Certificates live in the `acme_storage` volume and survive a recreate
- A hostname that needs to bypass ACME entirely can carry its own certificate: paste the PEM pair into that web's dialog, or set an instance-wide default under *Routing & TLS*
- Turn on HSTS only *after* certificates are being issued. It is in the GUI under *Routing & TLS* — Traefik sends it, since it terminates TLS. HSTS makes a certificate error impossible to click through for the whole `max-age`, so enabling it while still on the self-signed certificate locks browsers out. Turning it back off sends `max-age=0`, which releases browsers already pinned

## Configuration reference

### Core

| Environment variable | Description                            | Example               |
| -------------------- | -------------------------------------- | --------------------- |
| `REDIS_URL`          | Redis database URL used for SSE events | `redis://redis`       |
| `DB_URL`             | PostgreSQL host                        | `postgres`            |
| `DB_DATABASE`        | PostgreSQL database                    | `taranis-ng`          |
| `DB_USER`            | PostgreSQL user                        | `taranis-ng`          |
| `DB_POOL_SIZE`       | Maximum active pooled connections      | `100`                 |
| `DB_POOL_RECYCLE`    | Maximum pooled-connection age          | `300`                 |
| `DB_POOL_TIMEOUT`    | Pool connection timeout                | `30`                  |
| `GUNICORN_WORKERS`   | Gunicorn worker count                  | `AUTO`                |
| `TARANIS_NG_MAX_CONTENT_LENGTH` | Largest request body Core reads, in bytes | `104857600` |

`TARANIS_NG_MAX_CONTENT_LENGTH` is optional: without it the limit is 100 MB
(`104857600`). A request with a larger body is answered with `413 Request Entity
Too Large` before the body is read. Raise it if the attachments or imports of
your deployment are larger. Collectors send their news items in requests of at
most 20 MB, so only a single item over the limit, such as an e-mail with very
large attachments, is refused. The sign-in endpoints
(`/api/v1/auth/`) read 64 KB at most, and the endpoint that takes a SAML
response about 4 MB, however large this is set. The bundled
`docker-compose.yml` does not pass the variable on; set it under
`services.core.environment` in `docker-compose.override.yml`.

| Secret file             | Description                                                                           |
| ----------------------- | ------------------------------------------------------------------------------------- |
| `postgres_password.txt` | PostgreSQL password; initializes a fresh database but does not rotate an existing one |
| `jwt_secret_key.txt`    | JWT signing key; changing it invalidates existing tokens                              |
| `api_key.txt`           | Shared authentication key for Core and satellite services                             |

### Satellites

Collectors, bots, presenters, and publishers use `TARANIS_NG_CORE_URL` for the
Core endpoint and `api_key.txt` for shared authentication.

### GUI

| Environment variable           | Description            |
| ------------------------------ | ---------------------- |
| `VITE_APP_TARANIS_NG_CORE_API` | Core API URL           |
| `VITE_APP_TARANIS_NG_CORE_SSE` | Core SSE URL           |
| `VITE_APP_TARANIS_NG_URL`      | Public frontend URL    |
| `VITE_APP_TARANIS_NG_LOCALE`   | Default locale         |
| `NGINX_WORKERS`                | Nginx worker count     |
| `NGINX_CONNECTIONS`            | Connections per worker |

`VITE_APP_TARANIS_NG_LOCALE` is read from `.env`; the other `VITE_APP_*` values
are derived from `TARANIS_NG_HTTPS_URI` in `docker-compose.yml`.

The GUI supports Arabic (`ar`), Brazilian Portuguese (`pt-BR`), Czech (`cs`),
Dutch (`nl`), English (`en`), French (`fr`), German (`de`), Hindi (`hi`),
Italian (`it`), Japanese (`ja`), Kazakh (`kk`), Korean (`ko`), Polish (`pl`),
Russian (`ru`), Simplified Chinese (`zh-CN`), Slovak (`sk`), Spanish (`es`),
Thai (`th`), Turkish (`tr`), Ukrainian (`uk`), and Vietnamese (`vi`). English is
the fallback.

### Redis and PostgreSQL

Redis and PostgreSQL use their standard container configuration. If Redis
warns that host memory overcommit is disabled, follow the operating system's
Redis deployment guidance before using the instance under load.

## Upgrades

Do not use the fresh-install copy commands to upgrade an existing deployment.
Preserve `.env`, all secret files, PostgreSQL data, `core_data`, presenter user
templates, and collector storage. The repository does not provide a fully
validated upgrade-and-rollback procedure, so test restoration and review
release-specific migration notes before upgrading a production instance.

The GUI is now the Vue 3 application served at `/`; the former `/v2/` path and
the separate `gui-v3` service are gone. An existing `.env` that sets
`VUE_APP_TARANIS_NG_LOCALE` must rename it to `VITE_APP_TARANIS_NG_LOCALE`,
otherwise the forced locale is ignored.

## MCP companion

MCP is not bundled in this Compose stack. Install it separately and use only a
release that explicitly declares compatibility with the installed Taranis NG
version.

## Project links

- [Source code](https://github.com/SK-CERT/Taranis-NG)
- [Docker images](https://hub.docker.com/u/skcert)
- [Configuration how-to](https://github.com/SK-CERT/Taranis-NG/blob/main/docs/howto.md)
- [OSINT source catalog](https://github.com/SK-CERT/Taranis-NG/tree/main/resources/osint)
- [Issue tracker](https://github.com/SK-CERT/Taranis-NG/issues)
- Security reports: [incident@nbu.gov.sk](mailto:incident@nbu.gov.sk)
