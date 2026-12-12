# Running the fork at home

The fork builds the same single Docker image as upstream Mealie. Database
migrations run when the container starts, so an upgrade is: back up, swap the
image, start.

## Before the first switch

1. In the running Mealie, create a backup (Settings, Backups) and download
   the zip.
2. Stop the container and copy its data volume (the folder mounted at
   `/app/data`). With PostgreSQL, also take a `pg_dump` of the database.

The fork adds tables and columns. Upstream Mealie does not know them, so
going back to the upstream image means restoring this copy. A Mealie backup
zip made by the fork cannot be restored into upstream either.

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

by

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

- Migrations. Upstream adds migration files, and the chain must stay linear.
  After the rebase, set `down_revision` of the fork's first migration
  (`add_food_unit_conversions`) to the new upstream head and rename the
  fork's migration files so their timestamps sort after it.
  `tests/unit_tests/test_alembic.py` checks the chain. An instance that
  already ran the fork's migrations keeps working, because the revision ids
  do not change.
- Generated files (`frontend/app/lib/api/types/`,
  `tests/utils/api_routes/`, `mealie/schema/**/__init__.py`): take upstream's
  version and regenerate, as described in `chp/PLAN.md`.
- The upstream files each phase edits are listed in `chp/PLAN.md`.

After the rebase run `mise run py:check` and `mise run ui:check`, build the
image and upgrade a copy of the data before the real instance.

## Not verified

- The migrations and the delete rules were tested on SQLite only. Before
  switching a PostgreSQL instance, restore its dump into a scratch database
  and start the fork's image against that first.
- The Docker image was not built in the workspace the code was written in
  (no Docker there).
