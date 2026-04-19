# Integration tests

**What to do here**

- Add tests that start Docker Compose (Kafka + Postgres + API) or use [testcontainers](https://testcontainers.com/).
- Mark slow tests with `@pytest.mark.integration` and configure CI to run them on a schedule or optional job.
- Cover: ingest vital → Kafka → worker → DB row → GET latest matches expected schema.

Until infrastructure exists, keep this folder documented only or add skipped placeholder tests.
