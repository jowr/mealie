# Running the fork at home

The fork builds the same single Docker image as upstream Mealie. Database
migrations run when the container starts, so an upgrade is: back up, swap the
image, start.

## Before every switch or upgrade

1. In the running Mealie, create a backup (Settings, Admin Settings, Backups)
   and download the zip.
2. Stop the container and copy its data volume. With the volume name of
   `docker/docker-compose.yml`:

   ```bash
   docker compose stop mealie
   docker run --rm -v mealie-data:/data -v "$PWD":/backup alpine \
       tar czf /backup/mealie-data.tgz -C /data .
   ```

   With PostgreSQL, also take a dump (service, user and database names as in
   the instance's compose file):
   `docker compose exec -T postgres pg_dump -U mealie -Fc mealie > mealie.dump`.

The fork adds tables and columns. Upstream Mealie does not know them, so
going back to the upstream image means restoring this copy, not the backup
zip:

```bash
docker compose stop mealie
docker run --rm -v mealie-data:/data -v "$PWD":/backup alpine \
    sh -c "rm -rf /data/* && tar xzf /backup/mealie-data.tgz -C /data"
# PostgreSQL only:
docker compose exec -T postgres pg_restore -U mealie -d mealie --clean < mealie.dump
```

Then set the old image in the compose file and start it again.

## Build the image

On the machine that runs Mealie, or any x86-64 machine with Docker:

```bash
git clone https://github.com/jowr/mealie.git
cd mealie
git checkout chp/main
docker build --tag mealie-chp:latest --file docker/Dockerfile \
    --build-arg COMMIT="$(git rev-parse HEAD)" .
```

The build compiles the frontend and the Python package and takes several
minutes. To move the image to another machine without a registry:
`docker save mealie-chp:latest | ssh <host> docker load`.

## Public deployment with Caddy

Caddy sits in front of Mealie, gets and renews the HTTPS certificate, and
limits how many requests one address may send. Mealie itself has no port on
the host, so only Caddy can reach it. That matters because Mealie trusts the
client address in `X-Forwarded-For` from any sender.

Needed: a DNS name that points at the machine, ports 80 and 443 open or
forwarded to it, and the image built as described under "Build the image".
Port 80 is needed for the certificate and redirects to HTTPS.

In a folder on that machine, create four files.

`.env`, with the public name:

```bash
MEALIE_DOMAIN=mealie.example.com
```

`compose.yaml`:

```yaml
name: mealie

services:
  mealie:
    image: mealie-chp:latest
    restart: unless-stopped
    # no ports: only Caddy reaches Mealie, over the network of this compose file
    volumes:
      - mealie-data:/app/data/
    environment:
      BASE_URL: https://${MEALIE_DOMAIN}
      TZ: Europe/Copenhagen
      ALLOW_SIGNUP: "false"
      DB_ENGINE: sqlite
    env_file:
      - path: smtp.env
        required: false

  caddy:
    build:
      dockerfile: Dockerfile.caddy
    image: caddy-ratelimit:2
    restart: unless-stopped
    depends_on:
      - mealie
    ports:
      - "80:80"
      - "443:443"
      - "443:443/udp"
    environment:
      MEALIE_DOMAIN: ${MEALIE_DOMAIN}
    volumes:
      - ./Caddyfile:/etc/caddy/Caddyfile:ro
      - caddy-data:/data
      - caddy-config:/config

volumes:
  mealie-data:
    name: mealie-data
  caddy-data:
  caddy-config:
```

`Dockerfile.caddy`, because the rate limit is a plugin that the official
Caddy image does not contain:

```dockerfile
FROM caddy:2-builder AS builder
RUN xcaddy build --with github.com/mholt/caddy-ratelimit

FROM caddy:2
COPY --from=builder /usr/bin/caddy /usr/bin/caddy
```

`Caddyfile`:

```caddyfile
{
	order rate_limit before reverse_proxy
}

{$MEALIE_DOMAIN} {
	encode zstd gzip

	rate_limit {
		# the endpoints that make the server download a URL, see Mealie's security docs
		zone downloads {
			match {
				path /api/recipes/create/url /api/recipes/create/ai /api/recipes/*/image
			}
			key {remote_host}
			events 10
			window 1m
		}
		# everything else; the planner and shopping list make many small requests
		zone everything {
			key {remote_host}
			events 600
			window 1m
		}
	}

	reverse_proxy mealie:9000
}
```

For password reset mails, add a `smtp.env` next to them with the `SMTP_*`
settings (`SMTP_HOST`, `SMTP_PORT`, `SMTP_FROM_EMAIL`, `SMTP_USER`,
`SMTP_PASSWORD`, `SMTP_AUTH_STRATEGY`). Keep it out of any repository.

Change the default admin before the instance is reachable, since it starts
with `changeme@example.com` and `MyPassword`:

```bash
docker compose build caddy
docker compose run --rm -p 127.0.0.1:9091:9000 mealie
```

Open http://localhost:9091 (from another machine: `ssh -L 9091:localhost:9091
<host>` first), log in, change the admin's email and password under the
user profile, then stop it with Ctrl+C and start the whole stack:

```bash
docker compose up -d
docker compose logs -f caddy
```

Caddy logs "certificate obtained successfully" once HTTPS works. To start
with the data of an existing instance, restore its backup zip under
Settings, Admin Settings, Backups; its users and passwords replace the new
admin. Then invite the testers from the admin settings; sign-up stays closed.

The limits are 10 downloads and 600 requests per minute and address. Five
failed logins lock an account for 24 hours (Mealie's defaults). The data
volume is named `mealie-data`, so the backup commands above work unchanged.
Copy the backups off the machine regularly: Mealie keeps its backup zips in
the same volume.

## Public deployment with a Cloudflare Tunnel

The alternative to Caddy when the machine should open no ports, for example
a machine at home behind the router. A small `cloudflared` container keeps an
outgoing connection to Cloudflare; visitors reach Cloudflare at your domain,
and Cloudflare passes their requests down that connection to Mealie.

The cost: HTTPS ends at Cloudflare, so Cloudflare sees all traffic
unencrypted, passwords included, and the site is down whenever Cloudflare or
the tunnel is. The free plan limits uploads to 100 MB, so restore a large
backup zip locally (see the first start below), not through the site.

Needed: a Cloudflare account that runs the DNS of your domain (add the
domain and change its nameservers at the registrar), and the image built as
described under "Build the image".

In the Cloudflare Zero Trust dashboard:

1. Create a tunnel of type Cloudflared and copy its token.
2. Add a public hostname to it: your name, for example
   `mealie.example.com`, with service type HTTP and URL `mealie:9000`.
3. Optional, recommended during the test: an Access application for the
   same name with a policy that allows only the testers' email addresses.
   Anyone else is stopped at Cloudflare before reaching Mealie. The Mealie
   mobile apps and the Home Assistant integration call the API directly and
   are blocked by Access as well; exempting `/api` lets them through but
   removes most of the protection.

The menu names in the dashboard change from time to time, and these steps
were not run; check them against Cloudflare's documentation.

In a folder on the machine, create `.env`, keep it out of any repository:

```bash
MEALIE_DOMAIN=mealie.example.com
CLOUDFLARE_TUNNEL_TOKEN=<token from step 1>
```

and `compose.yaml`:

```yaml
name: mealie

services:
  mealie:
    image: mealie-chp:latest
    restart: unless-stopped
    # no ports: only cloudflared reaches Mealie, over the network of this compose file
    volumes:
      - mealie-data:/app/data/
    environment:
      BASE_URL: https://${MEALIE_DOMAIN}
      TZ: Europe/Copenhagen
      ALLOW_SIGNUP: "false"
      DB_ENGINE: sqlite
    env_file:
      - path: smtp.env
        required: false

  cloudflared:
    image: cloudflare/cloudflared:latest
    command: tunnel --no-autoupdate run
    restart: unless-stopped
    depends_on:
      - mealie
    environment:
      TUNNEL_TOKEN: ${CLOUDFLARE_TUNNEL_TOKEN}

volumes:
  mealie-data:
    name: mealie-data
```

`smtp.env` is optional, as in the Caddy setup. The first start is the same
as there, without building Caddy: change the default admin with
`docker compose run --rm -p 127.0.0.1:9091:9000 mealie` at
http://localhost:9091, stop it with Ctrl+C, then

```bash
docker compose up -d
docker compose logs -f cloudflared
```

cloudflared logs "Registered tunnel connection" once the site is reachable.
No firewall rule is needed for the tunnel: on a VM, only SSH has to stay
open.

Mealie limits failed logins per account (five, then 24 hours). Rate limits
per address are Cloudflare's rules here, not the Caddy plugin; the free plan
has few of them.

## Backups on Hetzner

Mealie makes a backup only when someone clicks the button, so a cron job
makes one every night and copies it off the server. Three layers:

1. A Mealie backup zip every night, kept 14 days in the data volume. It
   holds the database as JSON, the recipe images, avatars and `.secret`,
   and restores under Settings, Admin Settings, Backups, migrations
   included.
2. An encrypted copy of the zips and of the compose folder on a Hetzner
   Storage Box, with `restic`. Encrypted because the zip holds the password
   hashes and the session secret.
3. Hetzner's server backups (daily snapshots of the whole server, last seven
   kept, for a surcharge), plus a manual snapshot before each upgrade. That
   is the quick way back after a bad upgrade, not the backup itself: it
   lives in the same account, and a snapshot taken while SQLite writes may
   not be consistent.

The script assumes the compose files are in `/opt/mealie`. Save it as
`/usr/local/bin/mealie-backup.sh` and make it executable:

```bash
#!/bin/bash
# daily Mealie backup: zip in the volume, encrypted copy on the Storage Box
set -euo pipefail
cd /opt/mealie
docker compose exec -T -u 911 mealie python -c \
  "from mealie.services.backups_v2.backup_v2 import BackupV2; BackupV2().backup()"

ZIPS=/var/lib/docker/volumes/mealie-data/_data/backups
find "$ZIPS" -name 'mealie_*.zip' -mtime +14 -delete  # 14 days on the server

export RESTIC_REPOSITORY=sftp:storagebox:mealie RESTIC_PASSWORD_FILE=/root/.restic-password
restic backup "$ZIPS" /opt/mealie  # the zips and the compose files, .env included
restic forget --keep-daily 14 --keep-weekly 8 --keep-monthly 12 --prune

# optional: tell a monitor that the backup ran, so a silent failure is noticed
# curl -fsS -m 10 --retry 3 https://hc-ping.com/<uuid> > /dev/null
```

`-u 911` makes the zip belong to Mealie's own user, so it can be listed and
deleted on the backup page.

Once:

1. Order a Storage Box, enable SSH there and add the server's public key.
2. In `/root/.ssh/config`:

   ```
   Host storagebox
       HostName uXXXXXX.your-storagebox.de
       User uXXXXXX
       Port 23
   ```

3. `apt install restic`, put a long random password in
   `/root/.restic-password` (`chmod 600`), and keep it in your password
   manager too: without it the copy cannot be read.
4. `RESTIC_REPOSITORY=sftp:storagebox:mealie RESTIC_PASSWORD_FILE=/root/.restic-password restic init`
5. Run the script once by hand, then add `/etc/cron.d/mealie-backup`:

   ```
   15 3 * * * root /usr/local/bin/mealie-backup.sh
   ```

A cron job that fails says nothing, so use the monitor line at the end of
the script (healthchecks.io has a free plan) or check `restic snapshots` now
and then.

Restore:

- Lost or wrong data: restore a zip on the backup page. It replaces
  everything, users and passwords included.
- A lost server: on a new server, `restic restore latest --target
  /root/restore`, copy `/root/restore/opt/mealie` to `/opt/mealie`, build
  the image, do the first start, and restore the newest zip from
  `/root/restore` on the backup page.
- A bad upgrade: restore the Hetzner snapshot from before it.

Once a month, restore the newest zip in a local test container (see "Build
the image" and the first start under "Public deployment with Caddy"). That
is the only proof that the backups work.

## Switch the instance

In the compose file of the instance, replace the image

```yaml
    image: ghcr.io/mealie-recipes/mealie:<version>
```

by the tag built above

```yaml
    image: mealie-chp:latest
```

and run `docker compose up -d`. Watch `docker compose logs -f mealie` until
the migrations have run and the server answers.

Then, as an admin:

- Data Management, Food Unit Conversions, Seed: loads the starter set of
  typical weights. Existing conversions are kept.
- Check a few foods and set their shopping unit where the default (the larger
  unit) is not what you want on the list.

## Taking a new upstream release

```bash
git remote add upstream https://github.com/mealie-recipes/mealie.git   # once
git fetch upstream
git checkout mealie-next && git merge --ff-only upstream/mealie-next
git push origin mealie-next
git checkout chp/main && git rebase mealie-next
```

Where conflicts appear:

- Migrations. Never move or rename the fork's migrations once an instance
  has run them: Alembic only runs migrations after the stored revision, so
  an upstream migration put in front of the fork's would be skipped on that
  instance. Instead, set `down_revision` of the first new upstream migration
  to the fork's last migration. Upstream migrations made after the fork's
  sort after them by file name, which is the order
  `tests/unit_tests/test_alembic.py` checks. An upstream migration dated
  before the fork's last one has to be renamed to sort after it as well.
- Generated files (`frontend/app/lib/api/types/`,
  `tests/utils/api_routes/`, `mealie/schema/**/__init__.py`): take upstream's
  version and run `mise run dev:generate`. The generator also reorders the
  `__all__` lists of unrelated `__init__.py` files; revert those.

After the rebase run `mise run py:check` and `mise run ui:check`, build the
image and upgrade a copy of the data before the real instance.

## Not verified

- The Docker image was not built in the workspace the code was written in
  (no Docker daemon there).
- The backup command in the script was run against a fresh database and
  wrote the zip; the script itself, restic and the Storage Box were not run.
- Neither public deployment was run end to end. The Caddyfile was validated
  with Caddy 2.11.9 and the rate-limit plugin; the Cloudflare steps were not
  tried.
