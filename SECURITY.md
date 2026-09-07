# Security

This project is a local/self-hosted demo. It has no authentication, no rate
limiting, and no multi-tenancy. Do not put it on a public address.

## `/classify-url` — the one real attack surface

`POST /classify-url` hands a user-supplied URL to a `yt-dlp` subprocess. That is
a server-side request forgery surface: whatever the container can reach, the
caller can ask it to fetch.

### What is defended

- **The endpoint ships off.** `ENABLE_URL_CLASSIFY` defaults to unset, and the
  route returns `404` until it is set to `1`/`true`/`yes`/`on`. File upload is
  the primary interface and is unaffected.
- **Host allowlist.** With the flag on, the URL must resolve to a host in
  `URL_CLASSIFY_ALLOWED_HOSTS` (comma-separated; default: youtube.com, youtu.be,
  soundcloud.com, bandcamp.com, vimeo.com). Matching is exact or on a dot
  boundary, so `evil-youtube.com` and `youtube.com.attacker.test` are both
  rejected.
- **Scheme, port and credentials.** Only `http`/`https`, only the default ports,
  and no `user:password@` in the URL.
- **Size and duration caps.** `--match-filter duration < 900` rejects long
  media before download, `--max-filesize` (from `URL_CLASSIFY_MAX_MB`, default
  60) aborts an oversized one, and the file on disk is re-checked against the
  same cap because a chunked response need not declare a size. `--no-playlist`
  stops one URL turning into hundreds of downloads. The subprocess is killed
  after 180 seconds.

### What is *not* defended

- **DNS rebinding and redirects.** The allowlist is a pre-flight check on the
  URL string. `yt-dlp` then does its own DNS resolution and follows its own
  redirects, so a host that passes the check and subsequently resolves or
  redirects to an internal address is not caught. A check-then-fetch design
  cannot close this; closing it properly means resolving the host, pinning the
  connection to a vetted IP, and refusing redirects — which is not something
  `yt-dlp` exposes. **The feature flag is the actual containment**, not the
  allowlist.
- **The allowlisted hosts themselves.** Anything YouTube, SoundCloud or Bandcamp
  will serve, this service will fetch.
- **`yt-dlp`'s extractor surface.** It parses attacker-influenced pages. It is
  pinned but not sandboxed beyond the container.
- **Everything else.** No auth, no rate limiting, no quota on upload volume, no
  isolation between callers.

### If you enable it

Run the inference container on an internal network with egress restricted to
the allowlisted hosts. The application-level allowlist is not a substitute for
a network policy.

## Reporting

Open an issue. There is no embargo process; this is a demo project.
