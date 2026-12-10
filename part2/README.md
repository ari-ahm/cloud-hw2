# Lab queue

Run the supplied tests without Docker:

```sh
cd part2
python -m pip install -r requirements-dev.txt
pytest
```

The file-backed runtime uses only Python 3.12's standard library. Responses are plain
UTF-8 text with Content-Length. POST /join takes a JSON object with a name;
GET /health returns ok and POST /next removes the first person.

```sh
cp .env.example .env
# First stage: one app, host port taken from APP_PORT.
docker compose -f compose.single.yaml up -d --build
# Stop containers, keeping the named volume before changing topology.
docker compose -f compose.single.yaml down
# Final stage: shared queue, three apps, proxy publishes APP_PORT.
docker compose up -d --build --scale app=3
# nginx resolves app at startup. Restart after recreating/scaling app.
docker compose restart proxy
```

Import postman/lab-queue.postman_collection.json into Postman; update its
baseUrl if APP_PORT differs from 8000. Run health, join, invalid join, next,
then next empty. Do not run concurrent experiments on a queue with real data.

On a separate empty experimental queue:

```sh
python tools/concurrent_join.py --url http://localhost:8000 --drain
```

The queue volume and lock file must be shared by all replicas. Do not remove
queue.lock while apps are running. Container deletion preserves the volume;
`docker compose down -v` deletes it and its queue. Never retry a timed-out
mutation automatically: its result may already have been committed.

The unsafe implementation is retained in Git history for comparison. The
final implementation locks the entire read/change/write/result operation.

CI checks all branches and main pull requests. Only a push to main publishes
images and Pages and creates an annotated release tag. The build artifact
is transferred to the push job, so no second image build occurs. A release
name uses the UTC commit timestamp and 12-character SHA. Reruns reuse the
same name; existing tags must resolve to the same commit. Tag pushes are
excluded by the branch-only event filter, including when using a PAT.

Configure GitHub Pages source as GitHub Actions. Images are published to
`ghcr.io/<owner>/lab-queue`; make the package public after its first push.
The separate manual workflow accepts an existing Git tag, validates it,
and publishes that tag's sentence and version without making a commit.
Both Pages jobs share the pages-publication concurrency group. They cannot
deploy simultaneously; the last completed deployment controls the one site.
GitHub concurrency is not a FIFO queue and may replace pending runs.

## PostgreSQL and Prometheus

Run the bonus stack from `part2`. Copy `.env.example` to `.env.bonus` and
fill in three different passwords. The PostgreSQL image initializes the app
and monitoring roles from these values when its data volume is empty. Keep
this file local. The file and database variants use separate Compose projects.

```sh
dc() { docker compose --env-file .env.bonus -f compose.bonus.yaml "$@"; }
dc up -d --build --scale app=3
```

The proxy listens on http://127.0.0.1:18085 by default. Prometheus listens on
http://127.0.0.1:19090, with the three app replicas and the exporter listed
on its Targets page. PostgreSQL connects to the app and exporter over the
Compose network. Only the proxy and Prometheus listen on the host.

PostgreSQL commits each mutation in its own transaction. The transaction
lock serializes joins and takes across the replicas. The identity column
orders entries. The ticket is the count after insertion, and duplicate
names can appear in the queue. PostgreSQL stores its WAL and queue data in
`postgres-data`. Successful responses follow a commit with PostgreSQL's
default synchronous commit settings.

Use an empty disposable queue for the checks below:

```sh
python tools/concurrent_join.py --url http://127.0.0.1:18085 --drain
python tools/concurrent_take.py --url http://127.0.0.1:18085
python tools/bonus_load.py --url http://127.0.0.1:18085
```

To test persistence, join a name and run `dc up -d --force-recreate db`.
Once `GET /health` returns 200 again, `POST /next` returns that name.
To observe an outage, run `dc stop db`, send a valid join or health
request and verify HTTP 503, and compare `pg_up` with the exporter scrape
status. Then run `dc start db` and verify HTTP 200 and `pg_up=1`.
The queue length is sampled from PostgreSQL by each replica, so use
`max(queue_length)` for the shared queue. During a database outage it
reports NaN. See `bonus/queries.promql` for the load and outage queries.

`dc down` stops the bonus stack and keeps the named volumes. The proxy
resolves replicas at startup. Restart it after changing app addresses.
