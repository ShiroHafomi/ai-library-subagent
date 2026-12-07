# AI Library Assistant

Vietnamese library assistant using Deep Agents, LangChain/LangGraph, NVIDIA NIM, MySQL, and Chroma RAG. The Main Agent delegates book lookup, policy questions, borrow requests, and return requests to specialized agents.

## Requirements and setup

- Python 3.11+
- MySQL reachable with schema selected by `DB_NAME`
- NVIDIA API key (`NVIDIA_API_KEY`) from the NVIDIA API Catalog

Install dependencies and configure a local `.env` (never commit it):

```bash
pip install -r requirements.txt
python main.py
```

Configure `NVIDIA_API_KEY`, `NVIDIA_MODEL`, and `LOCAL_EMBEDDING_MODEL` in `.env` (the `.env.example` file provides defaults). NVIDIA API Catalog access may have free, rate-limited usage; check your account's current model availability and quota. Local multilingual embeddings download their model the first time they run and do not require an embedding API key. Configure the MySQL connection variables expected by `database/connection.py` (`DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASSWORD`, `DB_NAME`). For book search, provision `DB_READONLY_USER` and `DB_READONLY_PASSWORD` as a separate MySQL account. Grant only `SELECT` on the intended schema's `books` table (for example, `GRANT SELECT ON your_database.books TO 'library_reader'@'localhost';`). The operator must provision and verify these actual grants; toolkit table metadata and prompts are not access controls. Do not grant write privileges or access to unrelated tables.

At startup, the CLI initializes `books` and `user_memories`, then applies the additive circulation migrations to ensure `members`, `borrow_records`, and `member_credentials` exist. The configured MySQL account must have permission to create those tables. `INITIAL_MEMBER_NAME`, `INITIAL_MEMBER_ID`, `INITIAL_MEMBER_ACCOUNT`, and `INITIAL_MEMBER_PASSWORD` are read from the ignored local `.env` on every startup, so this CLI automatically authenticates that configured member without an interactive login. On first setup, the application stores an Argon2id hash in MySQL; the plaintext password remains only in the local `.env`. The configured member must be active and match the name/ID in the database.

A clear borrow or return request with one explicit book ID or borrow-record ID is handled directly without a separate `/confirm` command. Transactions remain disabled unless the operator supplies the official circulation policy via `CIRCULATION_POLICY_AUTHORITATIVE=true`, `CIRCULATION_LOAN_DAYS`, and `CIRCULATION_MAX_ACTIVE_LOANS` in `.env`; do not set these from the demo policy without approval. Policy RAG uses Chroma with local multilingual embeddings; the model downloads on first use and policy text is embedded on this machine. Run `python -m scripts.index_documents` after setup (and whenever the policy document or embedding model changes). Existing vectors from previous embedding models are not reused; indexing creates a separate collection. The sample `data/policy.md` is demo content, not an authoritative source of loan duration or loan limits.

## Borrow and return security status

Only the Book Agent receives LangChain `SQLDatabase` / `SQLDatabaseToolkit` tools for advisory reads of `books`, using `DB_READONLY_USER` and `DB_READONLY_PASSWORD`. Toolkit metadata is not authorization: the operator must provision and verify MySQL grants that allow only `SELECT` on `books` and deny writes and access to unrelated tables. Borrow and return remain narrow LangChain tools backed by parameterized domain SQL. Transactional reads, row locks, ownership checks, status revalidation, and writes stay on the same transaction connection; these must not be replaced with independent toolkit calls.

**The CLI automatically authenticates the single member configured in `.env`; it does not prompt for login.** The member must already be active or be safely provisioned from matching startup settings. The password stays in the ignored local `.env`, while MySQL stores only its Argon2id hash. A clear user request that names one book/loan ID authorizes that exact operation for the authenticated member; no separate `/confirm` command is needed. Borrow and return tools still reject writes without trusted context, and a model cannot change the authorized action or ID. The authoritative circulation policy must also be explicitly configured; demo policy values are not authoritative.

### Circulation schema bootstrap and authorization

`database/init_db.py` applies additive migrations `001_create_member_borrow_tables.sql` and `002_create_member_credentials.sql` at startup after creating the base `books` table. They create `members`, `borrow_records`, and `member_credentials` with `IF NOT EXISTS`; the credential table stores a password hash and references `members(id)`. The configured MySQL account therefore needs DDL permission for first-time startup. If the configured member is missing, startup can provision it using the values in `.env`; verify `DB_NAME` points to the intended environment first. Never apply migrations to production merely to run unit tests.

## Run tests

```bash
python -m unittest discover -v
```

The existing circulation tests use mocks. They verify transaction decisions but do not prove a live MySQL deployment, migration application, NVIDIA API connectivity/quota, or concurrent behavior against a real database. Use a dedicated disposable test database for any integration/concurrency testing; never point destructive tests at production.

## Common issues

- **NVIDIA API key missing or rejected:** configure `NVIDIA_API_KEY` in `.env`, and verify the key, model availability, and free-tier quota in the NVIDIA API Catalog.
- **Book lookup permission denied:** configure `DB_READONLY_USER` and `DB_READONLY_PASSWORD`; have the operator grant and verify only `SELECT` on the intended schema's `books` table. Do not use an administrator account.
- **Policy retrieval returns no indexed content:** run `python -m scripts.index_documents` and verify the Chroma data path.
- **Borrow/return are rejected in the CLI:** verify the four `INITIAL_MEMBER_*` settings and member status/identity in `.env`/MySQL, then verify the official `CIRCULATION_*` policy settings. State the action and one explicit book ID or borrow-record ID in your request; the CLI executes it without a separate confirmation command.
- **Circulation tables are missing:** `python main.py` applies the reviewed additive migration during startup, so the configured MySQL account needs DDL permission. Review the migration and verify `DB_NAME` before starting; if DDL is not permitted, have the database operator apply it through the approved process.

## Data and secret handling

Keep `.env`, credentials, local database files, Chroma indexes, caches, virtual environments, and generated archives out of source control and public release archives. Review archive contents before sharing.
