# Authentication in Taranis NG

Taranis NG supports **multiple simultaneous login methods** ("auth providers")
configured in the GUI under *Access Management → Login Methods* and stored in
the database. Any number of OpenID Connect, OAuth 2.0, SAML 2.0 and LDAP/Active
Directory providers can be enabled at the same time, next to local password
accounts. Passkeys (WebAuthn) are available on top of any of them - they are
user-owned credentials, switched on in *Access Management → Security*.

## Provider kinds

| Kind      | Login flow | Notes |
|-----------|------------|-------|
| `local`   | username + password form | passwords stored locally (werkzeug hash); at most one provider of this kind |
| `ldap`    | username + password form | direct bind via DN template, or search & bind with a service account |
| `oidc`    | browser redirect | discovery + JWKS-verified ID tokens (Authlib/PyJWT) |
| `oauth2`  | browser redirect | generic authorization-code flow + userinfo endpoint |
| `saml`    | browser redirect | SAML 2.0 web browser SSO (HTTP-Redirect request, HTTP-POST response) |

### LDAP transport and CA certificate

The server URL and the *Use TLS* switch together pick the transport:

| Server URL            | Use TLS on                          | Use TLS off |
|-----------------------|-------------------------------------|-------------|
| `ldaps://host`        | LDAPS (port 636)                    | LDAPS (port 636) |
| `ldap://host`         | StartTLS on port 389 before the bind | plain LDAP |
| `host` (no scheme)    | LDAPS (port 636)                    | plain LDAP |

Every TLS connection checks the server's certificate. StartTLS is required: when
the server refuses it, the login fails and no password is sent.

Paste the PEM CA certificate that validates the LDAP server into the LDAP
provider's *CA certificate* field. When the field is empty, the system trust
store is used.

Provider secrets (OIDC/OAuth2 client secret, LDAP bind password) and TOTP
seeds are encrypted at rest with the `secrets_encryption_key` Docker secret
(fallback: `jwt_secret_key`). **Changing the encryption key requires
re-entering all provider secrets and re-enrolling TOTP.**

## Redirect URI (OIDC / OAuth 2.0)

Register this callback URL at your identity provider:

```
https://<your-host>/api/v1/auth/oauth/<provider_slug>/callback
```

The URL is derived from the incoming request (honoring the reverse proxy's
`X-Forwarded-*` headers); if that does not work in your deployment, set the
provider's *Redirect URI override* field explicitly.

## Testing an OIDC / OAuth 2.0 configuration

*Test configuration* in the provider dialog checks the settings in the form
against the identity provider before they are saved: it resolves the endpoints
(fetching and validating the discovery document for OIDC), reads the signing
keys, and asks the token endpoint whether it accepts the client ID and secret.
Nothing is stored, and no state is created at the identity provider.

The credential check puts the **client ID and client secret** to the provider
directly, using the same client authentication a real login uses. It tries the
available checks in order of how sharply each isolates the credentials, and stops
at the first straight answer:

1. the **introspection endpoint** (RFC 7662), if discovery advertises one;
2. the **revocation endpoint** (RFC 7009), likewise.

   Client authentication is the only precondition of either, and both answer
   `200` for a token they have never heard of. Nothing but the credentials can
   change the outcome, so `200` means accepted and `401` means refused.
3. the **`client_credentials` grant**, which also authenticates the client and
   nothing else. An error about the grant rather than the client
   (`unsupported_grant_type`) still proves the credentials were accepted.
4. as a last resort, an **authorization code that was never issued**. This one
   assumes the server authenticates the client before it validates the grant
   (RFC 6749 section 5.2); implementations that check the code first would answer
   `invalid_grant` without ever reading the secret, so when the verdict rests on
   this probe alone the result is reported as *inconclusive* rather than as a
   pass.

A provider with no client secret configured (a public client) is told so
explicitly: the test can then only confirm that the identity provider knows the
client ID.

Editing a saved provider leaves the secret field blank to keep the stored
secret; the test then uses that stored secret, so it also catches a secret that
can no longer be decrypted after the secrets encryption key changed.

At login time the same distinction is kept: a provider whose credentials the IdP
refuses returns `provider_misconfigured` ("This login method is misconfigured")
rather than a generic authentication failure, and the IdP's own wording is
recorded in the audit log rather than shown to the user.

## PKCE (OIDC / OAuth 2.0)

Per-provider *PKCE code challenge method* selector (RFC 7636):

- `none` (default) -- no PKCE. Do not select this for a new production
  provider.
- `SHA256 code challenge` (`S256`) -- a fresh random `code_verifier` is
  generated per login attempt, `code_challenge = BASE64URL(SHA256(verifier))`
  is sent on the authorization request, and the verifier is replayed on the
  token exchange. Required by IdPs that mandate PKCE for confidential clients.
- `plain` -- legacy compatibility only. It sends the verifier itself in the
  browser-visible authorization request. It can still protect against theft of
  only the returned authorization code, but not an observer that also sees the
  initial authorization request. The GUI shows a warning and requires explicit
  confirmation before saving it.

Use `S256` whenever the provider supports it; the Core never silently falls
back to `plain` or `none`. The verifier and nonce are stored
behind an opaque Redis transaction handle and the callback atomically consumes
that handle, so they are neither carried through the browser nor replayable.

## SAML 2.0

A SAML provider works in one of two modes: pointed at a **single identity
provider** (the default, described here), or connected to a whole **federation**
through a discovery service (see [Federation mode](#federation-mode-discovery-service--wayf)
below). The single-IdP setup comes first; everything in it about the SP keypair,
attribute mapping and returning-user identification applies to federation mode too.

Give the identity provider these two URLs (both are shown in the provider
dialog once the provider has been saved, since they contain its id):

```
metadata:  https://<your-host>/api/v1/auth/saml/<provider_id>/metadata
ACS:       https://<your-host>/api/v1/auth/saml/<provider_id>/acs
```

The metadata endpoint publishes what this SP can actually do, so a federation
or IdP admin can register it without hand-writing XML.

### Configuring the identity provider

Paste the IdP's **metadata URL (or the XML itself)** into the provider dialog
and press *Load*. Three fields are filled in from it:

- the **entityID**,
- the **SSO endpoint** with the HTTP-Redirect binding (the one this SP uses),
- every **signing certificate** - `use="signing"` key descriptors and those with
  no `use` at all. Keys marked `use="encryption"` are ignored: they cannot
  verify a signature, and we never encrypt. Several signing certificates are
  kept, so an IdP key rollover does not break logins.

Everything can still be typed by hand. The certificate field takes the bare
base64 block exactly as it appears in `<ds:X509Certificate>` - the PEM armor is
added for you - and an unparsable certificate is rejected when the provider is
saved rather than at the first login.

The remaining field is the **SP entityID** the IdP issues assertions for; the
metadata URL above is a good choice, since entityIDs are conventionally
resolvable.

### Encrypted assertions and the SP keypair

A federation typically requires the assertion to be **encrypted to the service
provider's public key**, and its registration form then asks for an *encryption
certificate*. That certificate is **ours**, not the IdP's.

Press *Generate keypair* in the provider dialog: the private key is stored
encrypted (in the provider's `secret` column) and never shown again, and the
certificate is published in our metadata as
`<md:KeyDescriptor use="encryption">` - which is exactly what such a form wants.
Paste that certificate into its *encryption certificate* field.

Leave a registration form's **signing certificate** field empty: we do not sign
AuthnRequests, and our metadata says so (`AuthnRequestsSigned="false"`).

The assertion itself must still be **signed** - the signature is what we verify,
so an assertion that decrypts but is unsigned is unusable. An IdP that signs only
the *Response* and encrypts the assertion is therefore not supported.

(Unencrypted responses have no such restriction: a signature on the Response
alone is verified as it stands.)

Rotating the SP keypair means re-registering the new certificate at the IdP;
until then it keeps encrypting to the old key and logins fail.

Responses are signature-verified and checked for issuer, audience and validity
window (2 minutes clock skew allowed). RelayState and discovery state are opaque,
one-time Redis transactions. The signed bearer confirmation must bind both its
`InResponseTo` and Recipient to the stored request and ACS URL; a signed Response
Destination must match when present. Verified Response and Assertion IDs are
claimed atomically until the assertion expires, and oversized or non-canonical
HTTP-POST responses are rejected before XML validation.

Deployments upgraded while a SAML browser round-trip is already in progress
must restart that login: older signed-JWT RelayState values are deliberately not
accepted by the opaque-state flow. Keep a provider disabled until its metadata,
certificate, ACS registration and representative login have been tested.

### Identifying a returning user

Set **Stable identifier attribute** (`external_id_attr`) to an assertion
attribute whose value never changes for a given person (a unique ID or a
principal name). It is what links the account across logins.

Leave it empty **only** if the IdP issues a *persistent* NameID, which is then
used instead. A *transient* NameID changes every session: with the attribute
unset, each login would look like a brand-new person. If the attribute is
configured but the assertion does not carry it, the login is rejected rather
than silently falling back to the NameID.

### What the identity provider must do

- **Attributes are matched by their SAML `Name`**, never by `FriendlyName`. With
  the URI name-format that means the OID (e.g. `urn:oid:0.9.2342.19200300.100.1.3`
  for mail), so configure the attribute fields with exactly the `Name` the IdP
  sends. Multi-valued attributes yield their first value.
- **Sign the Assertion, the Response, or both.** When both are signed, the
  *assertion's* signature is the one verified - it is what covers the identity
  claims - and the response is reduced to that assertion before validation.
- **RSA with SHA-256** and exclusive canonicalization; SHA-1 is refused. The
  signing certificate must be embedded in the signature's `KeyInfo`.
- **Encryption is supported, but only with RSA-OAEP** key transport and AES-CBC
  or AES-GCM data encryption. The legacy `rsa-1_5` is refused on purpose (it is
  the Bleichenbacher padding-oracle construction). Without an SP keypair we
  advertise no key, and the IdP should then send the assertion in clear.
- Several signing certificates can be configured (they are all tried), so an
  IdP certificate rollover does not break logins - re-import the metadata while
  both keys are published.

AuthnRequests are not signed, single logout is not supported, and IdP-initiated
SSO is not supported (the RelayState must be one this SP minted when the login
started).

### Service information in the metadata

A federation registration form validates the SP metadata and requires
human-readable service information in it: a **display name**, a
**description**, an **information URL**, an **organization** and a
**technical contact**. The provider dialog has optional fields for these under
*Service information*; each is emitted into the metadata only when set, and
the values a federation lists in several languages are published for each
(the same text). The entityID must also be an **`https://` URL** (most
federations require this, and an IdP's schema validator may otherwise reject
the metadata) - and it must stay stable, because the IdP registration is keyed
on it. It should therefore **not** include the login method's database ID:
moving or recreating the method changes that ID, which would force a new
registration. The SP's own metadata URL is the canonical choice, and also what
the provider dialog suggests:

```
https://<your-host>/api/v1/auth/saml/<provider_slug>/metadata
```

It carries the provider *slug* (a URL-safe identifier derived from the
provider name).

### Federation mode (discovery service / WAYF)

Instead of one identity provider, a SAML provider can join a whole **federation**
(e.g. eduGAIN, InCommon, DFN-AAI). Turn on *Connect to a federation
(discovery service)* in the provider dialog. The user is then sent to the
federation's **discovery service** - a WAYF, "Where Are You From" - to pick their
home institution, and the chosen IdP is resolved from the federation's signed
metadata, so no IdP is registered by hand.

The flow adds a discovery hop in front of the ordinary one:

```
login  ->  discovery service (user picks an institution)
       ->  AuthnRequest to the chosen IdP  ->  HTTP-POST response to the ACS
```

so a third URL joins the two above, likewise shown once the provider is saved:

```
discovery response:  https://<your-host>/api/v1/auth/saml/<provider_id>/disco
```

It is published in our metadata as an `<idpdisc:DiscoveryResponse>`, which is how
the discovery service validates the `return` address we hand it - registering the
metadata URL is enough. This follows the SAML Identity Provider Discovery Service
protocol, so it works with any federation's discovery service.

Federation mode replaces the single IdP's SSO URL and certificate with:

- **Discovery service (WAYF) URL** - where the user picks an IdP, e.g.
  `https://discovery.example.org/wayf`.
- **Federation metadata URL** - the signed aggregate, e.g.
  `https://metadata.example.org/entities/federation`.
- **Federation metadata signing certificate** - the **trust anchor** (below).

Everything else - the SP entityID, the attribute mapping, the SP keypair for
encrypted assertions - is shared with the single-IdP mode.

#### The trust anchor is everything

The federation metadata is fetched over the network, so it is trusted only after
its XML signature verifies against the certificate pinned in the *Federation
metadata signing certificate* field, and an identity provider is only ever
resolved from the **verified** document. An IdP that is not in the verified
metadata can never be used - neither to redirect the user to, nor to accept a
response from. Skipping that check would let anyone able to intercept the fetch
inject a rogue IdP and forge logins.

Obtain the trust anchor **out of band** from the federation operator - not from
the metadata itself - and cross-check its fingerprint against their published
value. A metadata-signing key rollover is handled by pasting the old and the new
certificate together (a PEM bundle). The same signature profile as for assertions
applies: exclusive canonicalization, an enveloped signature and SHA-256; a
federation that signs its metadata with SHA-1 or a different transform set is out
of scope.

The verified metadata is cached in memory and refreshed automatically. A newly
fetched document whose `validUntil` is malformed or expired is rejected, and a
stale cached document is never served after its signed `validUntil`. Press
*Verify federation* in the dialog to fetch and verify the metadata and report
how many identity providers it yields before saving.

#### Restricting the identity provider list (discovery filter)

By default the discovery service lists every IdP in the federation. The optional
**Discovery service parameters** field is appended to the discovery URL verbatim.
Many federations accept a `filter` (or similar) parameter here that restricts
the listed IdPs - obtain the value from the federation operator and paste it in
URL-ready:

```
filter=eyAgImFsbG93SG9zdGVsIjogdHJ1ZSB9
```

This is the only federation-specific setting; the field is an opaque pass-through,
so another federation's discovery parameters go in exactly the same place.

#### Each IdP speaks only for its own users

Every IdP in a federation can sign a valid assertion, and a federation has
hundreds of them, so a valid signature alone says nothing about *whose* account
the assertion may log into. Two checks keep each IdP to its own users:

- **Scopes.** The federation metadata registers the domains each IdP may assert
  scoped values for (`<shibmd:Scope>`, on the entity or its `IDPSSODescriptor`).
  A username or stable identifier of the form `user@domain` must fall within one
  of them: a literal scope covers its domain and subdomains (`example.org` covers
  `cs.example.org`), a `regexp="true"` scope must match the whole domain. An
  assertion outside the IdP's scopes is refused (login error `scope_mismatch`,
  both sides in the audit log). An out-of-scope `mail` is not refused but
  dropped, so it can neither pass the *allowed e-mail domains* filter nor land in
  the profile. A scope whose regular expression does not compile is skipped.
- **Issuer binding.** An identity link records the IdP (entityID) it was created
  through and works only through that IdP; another IdP asserting the same
  identifier gets login error `idp_mismatch` and is never provisioned instead.
  Links from before this check, and links an administrator enters by hand, have
  no IdP yet: the first login whose *scoped* username equals the link's username
  binds it. A link's IdP is cleared by removing the link, saving the user, adding
  it again and saving again; the next login with that scoped username binds it
  anew (to whichever IdP that login comes through, so do it only when you know
  which institution the user now signs in with).

Use a scoped username attribute (`eduPersonPrincipalName`, or `subject-id`) in
federation mode. An unscoped username (`alice`) proves nothing about the
institution, so in federation mode it never adopts an orphaned account and never
binds an existing link; new accounts it provisions are bound to their IdP as usual.
Removing a link therefore does not help an unscoped username: the account is left
without the link, the next login is refused as `USERNAME_COLLISION`, and adding
the link back gives one without an IdP that this username can never bind. Two ways
out: switch the provider's username attribute to a scoped one (existing links then
bind at each user's next login, as above), or delete the account so that the next
login provisions a new one with the provider's default roles.

The stable identifier is checked like the username when it has the form
`user@domain`. The default stable identifier is the NameID, which some IdPs set to
the user's e-mail address: when that address is outside the IdP's scopes, every
login through it is refused as `scope_mismatch`. Map the stable identifier to a
scoped attribute instead (`pairwise-id`, `subject-id`, `eduPersonUniqueId`).
An IdP that changes its entityID is a different IdP to its existing links: its
users get `idp_mismatch` until each link's IdP is cleared as described above.

A single-IdP provider has one IdP chosen by the administrator: no scopes are
checked, and the issuer is only recorded on the link.

## User provisioning and identity linking

Each external identity (an OIDC `sub`, an LDAP DN) is linked to exactly one
local user account through the *Login identities* table in the user dialog.
**One user can hold identities at many providers** and log in through any of
them - this also allows converting a local account to OIDC (link the identity,
optionally remove the local password) and back.

What happens when an unknown identity logs in depends on the provider's
*Provisioning* setting:

- **Linked users only** (default): the login is rejected until an
  administrator links the identity to a user. Recommended for public IdPs.
- **Auto-create, admin approves**: a new user is created with the provider's
  organization and default roles in the *pending* state; login is blocked with
  "awaiting administrator approval" until an admin approves the user in
  *Access Management → Users*.
- **Auto-create active**: as above, but the user is active immediately
  (for trusted corporate IdPs).

An optional **allowed e-mail domains** filter further restricts auto-creation.
If the reported username collides with an existing account, the login is
rejected - an administrator resolves this by linking the identity to the
existing account.

One case is settled without an administrator: an account holding **no local
password, no identity at any provider and no passkey** is an orphan - nothing
can log into it - and is adopted by the provider instead of being reported as a
collision. Such accounts are left behind when the provider that created them is
deleted (deleting a login method removes its identity links) or when a user's
identities are cleared, and before this they blocked the same person from ever
being provisioned again. An account that still has a password, a passkey, or an
identity at another provider belongs to somebody and is never adopted (TOTP does
not count - it is only ever a second factor).

**Adoption re-provisions the account, it does not inherit it.** Roles,
permissions, organization, display name, e-mail and status are all reset to what
a first login through that provider grants, so the outcome is exactly what you
get by deleting the orphan and letting it be created afresh. This matters for
two reasons: an orphaned *administrator* account would otherwise hand its rights
to whoever can present that username at the identity provider, and an orphan left
in the *active* state would otherwise walk straight past the approval step that
"auto-create, admin approves" promises. An enrolled TOTP secret is the one thing
kept, which makes adoption fail closed - whoever claims the account is challenged
for a code they do not have.

Adoption therefore grants nobody any authority they could not already obtain by
signing in with a username no account is using. If even that is more than your
identity provider's usernames should be trusted with, set the provider to
*Linked users only*, which never auto-provisions and never adopts.

A login that fails part way through provisioning rolls its account back, so a
misconfigured provider cannot leave a half-created user behind either.

Users can be **disabled** at any time; this blocks new logins and invalidates
existing sessions on their next request.

## Two-factor authentication and passkeys

- Any user can enroll **TOTP** (authenticator app) and register **passkeys**
  in the user menu under *Security*.
- **A factor the user enrolled is always demanded**, no matter which provider
  they signed in with. A second factor belongs to the user, not to the provider:
  skipping it for redirect logins would leave the external path weaker than the
  local one, and whoever held the account at the identity provider could pick
  that path to walk around it.
- **Four levels can require a second factor, and they are OR-ed** - whichever is
  strictest wins, and no level can relax another:

  | Level | Where |
  |-------|-------|
  | site | *Access Management → Security* |
  | organization | the organization dialog |
  | login method | the provider dialog |
  | user | the user dialog |

  A user caught by any of them and holding no factor sets one up at their next
  login, choosing between an authenticator app and - where the site accepts
  passkeys as a second factor - registering a passkey there and then. Registering
  it *is* the factor (the authenticator has just verified them), so the login
  completes without a further step. See `mfa_required()` in
  [auth_manager](../managers/auth_manager.py).
- A redirect login (OIDC/OAuth2/SAML) is mid-browser-redirect when the challenge
  is raised, so it cannot be answered with a JSON body. The core stores the
  result behind an opaque one-time redemption handle in an HttpOnly cookie; the
  GUI exchanges it through the same-origin redemption endpoint and then runs
  the same TOTP/passkey step a form login would have run.
- Passkeys are switched on site-wide in *Access Management → Security*, and
  **where they may be used is two further switches in the same place**:
  *allow signing in with a passkey* (the passwordless "Sign in with a passkey"
  button, discoverable credentials) and *accept passkeys as a second factor*.
  Either may be turned off on its own - a site can offer passkeys purely as a
  second factor, or purely as a way in - but not both, which would leave a
  feature nothing could use. With the second-factor switch off, TOTP is the only
  accepted second factor and a user who owns nothing but passkeys is sent through
  TOTP enrollment.
- **A passkey sign-in is a first factor like any other**, and runs the same status
  and MFA gates a password login runs. Where a second factor applies, it is asked
  for, and **only TOTP can satisfy it**: another credential from the authenticator
  that has just been presented proves nothing new, so a passkey is never offered
  as the second factor of its own login. The login-method level of the policy has
  no provider to read here - passkeys belong to users, not to a provider - so it
  is taken as the strictest of the enabled providers the account is linked to.
  Otherwise *require MFA* on a provider would be sidesteppable by choosing the
  passkey button.
- The second-factor step is carried by a scoped token that lives
  `SCOPED_TOKEN_MINUTES` (5). When it runs out, every endpoint continuing that
  login answers **401 `MFA_TOKEN_INVALID`** rather than a bare authentication
  failure, and the GUI says the sign-in session expired and returns to the first
  factor. A bare 401 there rendered as "username or password is incorrect" on a
  screen that asks for neither, and left the person on a step that could no
  longer complete. Note that a **redirect login spends part of that budget
  before the person ever sees the screen** - the token is minted at the IdP
  callback, and the redirect, the app boot and the redemption round trip all
  come out of it.
- Administrators can reset a user's MFA (*Reset MFA* in the user dialog) as a
  recovery path; `manage.py account` remains available for CLI recovery.
- WebAuthn requires a secure context: HTTPS, or plain HTTP only on localhost.
  The relying-party ID must match the site's domain.
- The GUI document must also be **allowed to call WebAuthn by its
  `Permissions-Policy`**. `publickey-credentials-get=()` is an *empty* allowlist
  and disables the feature for the page's own origin, not just for cross-origin
  frames: the browser then throws `NotAllowedError` and no passkey can be used,
  to sign in or as a second factor, while registration keeps working (a missing
  `publickey-credentials-create` falls back to its `(self)` default). Both are
  spelled out as `(self)` in `src/gui/extras/security-headers.inc`. A
  deployment that terminates TLS behind its own reverse proxy must not overwrite
  that header with a stricter one.
- Passkeys are **not** an identity provider: they are credentials owned by
  users. The site-wide relying-party configuration (enable switch, rp_id,
  rp_name, allowed origins) lives in *Access Management → Security*, and the
  public `/auth/methods` endpoint reports it as a `passkey_enabled` flag rather
  than as a login method.

## The session: a cookie for browsers, a token for scripts

- **In a browser the access token is in an HttpOnly cookie** (`taranis_session`),
  where no script on the page can read it. The GUI asks for it by sending
  `"session": "cookie"` with the call that completes a sign-in, and gets back who
  signed in and for how long, never the token itself. See
  [session_cookie](session_cookie.py).
- **The cookie alone authenticates nothing.** A browser adds it to every request,
  also to one that a link or an image in a news item causes. Every call, reads
  included, must therefore repeat the value of the readable `taranis_csrf` cookie
  in the `X-CSRF-TOKEN` header. Without it the answer is 401.
- **Scripts sign in as before**: without `"session"` the answer of `/auth/login`
  carries `access_token`, to be sent as `Authorization: Bearer <token>`. An API
  key is still the better choice for anything that runs unattended.
- `GET /auth/session` tells a page that was just loaded whose session the browser
  holds, or answers 204. The user's name and permissions are only there and in the
  answer to a sign-in or a refresh, no longer in the token.
- The tabs of a browser share one session. Signing out in one signs out all.
- **The GUI and the API must be reached under the same host name.** The cookies
  are `SameSite=Strict` and belong to one host. Another port is fine, which is
  what a development GUI uses; `localhost` with `127.0.0.1` is not.
- The cookies are marked `Secure` when the request came over HTTPS. A proxy in
  front of Traefik has to pass that on, see `TRUSTED_PROXY_HOPS` in
  `docker/.env.example`.

## Removed environment-based configuration

The environment-selected authenticators are gone. Core ignores
`TARANIS_NG_AUTHENTICATOR` (and logs a warning at startup when it is set to
anything but `password`), as well as `LDAP_SERVER`, `LDAP_BASE_DN`,
`LDAP_CA_CERT_PATH`, `OPENID_LOGOUT_URL`, the `KEYCLOAK_*` variables, the
`keycloak_*` Docker secrets and the GUI variables
`VUE_APP_`/`VITE_APP_TARANIS_NG_LOGIN_URL` and `..._LOGOUT_URL`. Nothing
converts them automatically. Before upgrading a deployment that used them:

1. Sign in with a local account that holds `CONFIG_USER_UPDATE` (the seeded
   `admin`, for example).
2. Create the matching provider under *Access Management → Login Methods*:
   an `ldap` provider for the former `LDAP_SERVER`/`LDAP_BASE_DN` pair (the old
   behaviour is a direct bind with `uid={username},<base DN>`; paste the CA
   certificate into the *CA certificate* field), or an `oidc` provider pointing
   at the Keycloak realm (`https://<keycloak>/realms/<realm>`).
3. Link the existing users to the new provider in their user dialog. An
   unlinked login whose username already belongs to an account is refused
   (`USERNAME_COLLISION`), never merged; only accounts with no password,
   identity or passkey are adopted on first login, and not at all when the
   provider's provisioning mode is `manual`.
