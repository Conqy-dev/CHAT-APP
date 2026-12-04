# ConqChat

[![CI](https://github.com/Conqy-dev/CHAT-APP/actions/workflows/pipeline.yml/badge.svg)](https://github.com/Conqy-dev/CHAT-APP/actions/workflows/pipeline.yml) [![Deploy](https://github.com/Conqy-dev/CHAT-APP/actions/workflows/deploy-oche.yml/badge.svg)](https://github.com/Conqy-dev/CHAT-APP/actions/workflows/deploy-oche.yml)

A multi-user, real-time chat application that demonstrates the TCP/IP transport layer (CSC 423 practical assignment). Users chat one-to-one from a **terminal client over raw TCP sockets** (port 5000, newline-delimited JSON) or from a **browser over WebSockets** (port 8000). Both kinds of client share the same accounts and conversations. Messages are stored in **SQLite**.

**Live demo:** **http://102.37.98.57** (web) · TCP chat: `python client/chat_client.py --host 102.37.98.57 --port 5000` *(see [Deployment](#deployment))*

## Features

- Register, log in and log out (passwords hashed with Argon2; signed session cookie)
- Search users and start a private conversation
- Real-time delivery to every open device of both users over WebSockets
- Message history with paging, stored in SQLite
- Automatic reconnection when the connection drops
- The last open conversation is reopened after a page refresh
- Responsive layout for desktop and mobile

## Tech stack

| Layer | Technology |
|---|---|
| Frontend | HTML, CSS, vanilla JavaScript (`fetch` + `WebSocket`) |
| Backend | Python, FastAPI, uvicorn (ASGI server) |
| Database | SQLite (single file `data/chat.db`) via SQLAlchemy |
| Deployment | Microsoft Azure VM (Ubuntu 22.04), nginx reverse proxy, systemd, GitHub Actions CI/CD |

## Architecture

```
 Browser ───TCP :80────┐        Azure VM 102.37.98.57 (Ubuntu 22.04)
 (HTTP + WebSocket)    │  ┌─────────────────────────────────────────────────┐
                       └─▶│ nginx ──TCP 127.0.0.1:8000──▶ uvicorn/FastAPI   │
 Terminal client ─TCP :5000──────────────────────────▶  TCP chat server    │
 (chat_client.py)         │                                 │ file I/O      │
                          │                         SQLite data/chat.db     │
                          └─────────────────────────────────────────────────┘
                      Firewall: 80, 5000 and 22 (SSH, key-only) accept connections
```

- **HTTP** (request/response) is used for login, search, conversations and loading history.
- **WebSocket** (one long-lived TCP connection per browser tab) is used to send and receive chat messages instantly. The server pushes new messages without the client asking.
- **Raw TCP on port 5000** (newline-delimited JSON) is used by the terminal client; terminal and browser users can chat with each other.

## Project structure

```
app/
  main.py                 routes: HTTP API + WebSocket endpoint
  connection_manager.py   tracks open WebSockets per user, broadcasts messages
  models.py               database tables: users, conversations, messages
  schemas.py              request validation (username/password/message rules)
  security.py             password hashing
  database.py             database connection and sessions
  config.py               settings loaded from .env
static/                   frontend: index.html, style.css, app.js
tests/                    end-to-end tests (real server over TCP)
deploy/                   nginx config, systemd service, server setup script
docs/deploy-azure.md      step-by-step Azure deployment guide
```

## Running locally

**Requirements:** Python 3.10+. The database is SQLite: a single file, `data/chat.db`, created automatically; nothing to install.

1. **Configure:** copy `.env.example` to `.env` and fill it in:
   ```ini
   SECRET_KEY=<random string>   # generate: python -c "import secrets; print(secrets.token_hex(32))"
   DATABASE_URL=sqlite:///data/chat.db   # optional: this is the default
   COOKIE_SECURE=false          # true only when served over HTTPS
   ```
2. **Install** (Windows PowerShell; on macOS/Linux use `source .venv/bin/activate`):
   ```powershell
   python -m venv .venv
   .venv\Scripts\activate
   pip install -r requirements.txt
   ```
3. **Run:**
   ```powershell
   uvicorn app.main:app --reload
   ```
4. Open **http://127.0.0.1:8000**. Tables are created automatically on first start. To chat with yourself, use a second browser or an Incognito window and log in as another user.

## Terminal (raw TCP) client

With the server running (it opens TCP port 5000 next to the web app):

```powershell
python client/chat_client.py --host 127.0.0.1 --port 5000
/register alice password1      # or /login
/chat bob                      # then type messages
/ping   /history   /list   /quit (clean FIN)   /crash (abort with RST)
```

The message format and framing are documented in **[docs/protocol.md](docs/protocol.md)**. To watch framing live, run the server with `LOG_LEVEL=DEBUG`, then run `python tools/framing_demo.py`. Connection and error logs are written to `logs/server.log`.

| Setting (.env) | Default | Meaning |
|---|---|---|
| `TCP_HOST` | `0.0.0.0` | interface the TCP chat server listens on |
| `TCP_PORT` | `5000` | TCP chat port |
| `LOG_LEVEL` | `INFO` | `DEBUG` also logs every read and its frames |
| `LOG_FILE` | `logs/server.log` | connection/error log |

## TCP experiments and TCP/UDP comparison

- `tools/tcp_udp_compare.py`: echo server and client that send numbered messages over TCP or UDP and record received count, order, RTT and throughput (CSV in `experiments/results/`).
- `experiments/run_experiments.sh`: runs the four Wireshark experiments (handshake, loss/retransmission with `tc netem`, FIN vs RST termination, flow control/performance) on Linux and saves `.pcap` files.

## Report, diagrams and test log

- Technical report: [docs/report/ConqChat_Technical_Report.pdf](docs/report/ConqChat_Technical_Report.pdf) (Word version alongside; rebuild with `node build_report.js`)
- Application architecture diagram: [docs/diagrams/application-architecture.png](docs/diagrams/application-architecture.png)
- Test log: [docs/test-log.md](docs/test-log.md)

## Testing

```powershell
pip install -r requirements-dev.txt
python -m pytest
```

The tests start the real server on a free port with a temporary SQLite database (your `data/chat.db` is untouched) and connect over real TCP sockets. They cover:

- accounts and validation rules
- search
- conversation access control
- message history and paging
- two users chatting live over WebSockets
- invalid WebSocket events
- rejected handshakes (not logged in, or from another website)

## CI/CD pipeline

Two GitHub Actions workflows: [`pipeline.yml`](.github/workflows/pipeline.yml) (**CI**) and [`deploy-oche.yml`](.github/workflows/deploy-oche.yml) (**Deploy Oche**, CD):

| Stage | Trigger | Steps |
|---|---|---|
| **CI** | every push and pull request | fresh Ubuntu runner → install dependencies → syntax checks (Python, shell, JavaScript) → full test suite (41 tests, real server over real TCP sockets) |
| **CD** | CI finished successfully on `main` (or manual run) | SSH to the cloud VM (`appleboy/ssh-action`) → clone on first run, `git reset --hard origin/main`, `deploy/setup.sh` (restarts the systemd service) → **smoke test from the internet**: `GET /health` and a raw TCP `ping` on port 5000 ([`tools/smoke_test.py`](tools/smoke_test.py)) |

CD is skipped until these repository **secrets** exist (**Settings → Secrets and variables → Actions**): `VM_HOST` (VM public IP), `VM_USER` (e.g. `azureuser`), `VM_SSH_KEY` (private key, created with `bash deploy/azure.sh ci-key`; open SSH to GitHub's runners with `bash deploy/azure.sh allow-ci`).

## Deployment

The app runs on a **Microsoft Azure virtual machine** (Ubuntu 22.04, Python 3.10) at **http://102.37.98.57**:

- **nginx** listens publicly on port 80 and forwards requests (including WebSocket upgrades) to **uvicorn** on `127.0.0.1:8000` (not reachable from outside).
- The **TCP chat server** listens on `0.0.0.0:5000` for terminal clients.
- **systemd** (service `conqchat`) keeps the app running and restarts it after a crash.
- **SQLite** stores everything in `data/chat.db` (no database server or port).

**Automatic deployment:** every push to `main` that passes CI is deployed by the **Deploy Oche** workflow (see [CI/CD pipeline](#cicd-pipeline)).

**Manual setup on a fresh Ubuntu server** (ports 22, 80 and 5000 allowed in the cloud firewall):

```bash
git clone https://github.com/Conqy-dev/CHAT-APP.git oche
cd oche
bash deploy/setup.sh
```

The script installs everything, writes the secrets, starts the service and prints the public URL. Full instructions, costs, firewall rules and troubleshooting are in **[docs/deploy-azure.md](docs/deploy-azure.md)**.

**Check a deployment from anywhere:** `python tools/smoke_test.py --host 102.37.98.57`

## API reference

| Method | Path | Purpose |
|---|---|---|
| POST | `/api/register` | Create an account and log in |
| POST | `/api/login` | Log in |
| POST | `/api/logout` | Log out |
| GET | `/api/me` | Current user |
| GET | `/api/users?search=` | Search users |
| POST | `/api/conversations/{user_id}` | Start (or reopen) a conversation with a user |
| GET | `/api/conversations` | List my conversations, most recent first |
| GET | `/api/conversations/{id}/messages?limit=&before_id=` | Message history (paged) |
| POST | `/api/conversations/{id}/messages` | Send a message over HTTP (also pushed live) |
| GET | `/health` | Health check |
| WS | `/ws` | Real-time connection (requires login cookie) |

Interactive API docs: **http://127.0.0.1:8000/docs**

**WebSocket events (JSON):**

```jsonc
// client → server
{"type": "send_message", "conversation_id": 1, "content": "Hello"}

// server → both users in the conversation
{"type": "new_message", "message": {"id": 7, "conversation_id": 1, "sender_id": 2,
  "content": "Hello", "created_at": "...", "read_at": null}}

// server → sender, if the event was invalid
{"type": "error", "message": "Conversation not found"}
```
