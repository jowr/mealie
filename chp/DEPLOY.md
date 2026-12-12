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
