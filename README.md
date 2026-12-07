<!-- SPDX-FileCopyrightText: 2026 TOSSI Foundation -->
<!-- SPDX-License-Identifier: Apache-2.0 -->

<p align="center">
  <img src="docs/images/tossi_logo.webp" width="96" alt="TOSSI logo">
</p>

<h1 align="center">TOSSI ANAF Registry</h1>

<p align="center">
  The A2A-T agent registry of TOSSI ANAF: every TOSSI agent registers here with its skills, and the agents and the orchestration find each other through it.
</p>

<p align="center">
  <a href="https://github.com/TOSSI-Foundation/TOSSI-ANAF"><b>TOSSI ANAF agents</b></a>
  &nbsp;·&nbsp;
  <a href="https://github.com/TOSSI-Foundation/tossi-anaf-orchestration">Orchestration</a>
  &nbsp;·&nbsp;
  <a href="https://tossi.org/docs/">Documentation</a>
  &nbsp;·&nbsp;
  <a href="#build-from-source">Build from source</a>
</p>

## Overview

TOSSI ANAF Registry stores the Agent Cards of the agents of TOSSI ANAF (Autonomous Network Agentic Framework). An
Agent Card describes an agent, its address and its skills. The [TOSSI ANAF agents](https://github.com/TOSSI-Foundation/TOSSI-ANAF)
register their cards when they start and send heartbeats. [TOSSI ANAF Orchestration](https://github.com/TOSSI-Foundation/tossi-anaf-orchestration)
reads the cards to plan workflows and to check that every agent and skill in a plan exists.

TOSSI ANAF Registry is based on the A2A-T Registry Center of the OpenAN project
([project-openan/registry-center](https://github.com/project-openan/registry-center), Huawei Technologies).

On the TOSSI platform it runs as a container, installed with the NMS and the agents by `./tossi install`
(TOSSI-DEPLOY).

| Item | Value |
|---|---|
| Language | Python 3.12 (server, FastAPI), JavaScript (web front end, React and Vite) |
| Port | 5000 in `etc/conf/server.conf`; the container image sets 8080 |
| Licence | Apache-2.0 |

## Features

| Feature | Description |
|---|---|
| Agent Cards | Register, read, update and remove Agent Cards, by organization and name. |
| Semantic search | Find the agents that match a task, using a model (`agent-cards/semantic-query`). |
| Signatures | JWS signature checks on Agent Cards, with backend keys or a `jku` lookup limited by `jwk_allowlist`. The registry can sign what it returns (`registry.sign.enabled`). |
| Owner isolation | A card can be changed only by its owner (`owner.isolation.enabled`). |
| Approval | Optional review: with `agent_approval_enabled`, new agents start as `registered` and are published by an administrator. |
| Tags and content checks | Tags on agents, and a blacklist check of cards at registration. |
| Health | Agents send heartbeats; a background task classifies each agent's health and publishes the changes. |
| Change broadcast | Webhook subscriptions with HMAC-signed events, and a change feed (`changes`) to reconcile. |
| Storage | File (default), SQLite, PostgreSQL or GaussDB (`etc/conf/persistence.conf`). |
| Security and audit | TLS with optional client certificates, rate limits per endpoint, and an audit log. |
| Administration | A command line tool (`python -m agent_registry.cli`) and a web front end (`registry-center-web/`). |
| Knowledge graph | A knowledge graph API backed by Neo4j (`knowledge-graph-openapi.yaml`). |

## What TOSSI adds

The TOSSI Foundation changes, as listed in [NOTICE](NOTICE) and the git history:

- **Write authentication.** Every request that changes data (any method other than GET, HEAD and OPTIONS) must carry
  `Authorization: Bearer <token>`. The token is `TOSSI_REGISTRY_TOKEN`, or `TOSSI_AGENT_TOKEN` when the first is not
  set. Reads and the semantic search stay open. With neither variable set, the check is off (development). This
  check comes before, and does not replace, the signature, owner and approval checks.
- Renamed to TOSSI ANAF Registry and adapted to run with the TOSSI agents.

## Interfaces

All routes are under `/rest/v1/registry-center`:

| Route | Use |
|---|---|
| `POST`, `GET /agent-cards` | Register Agent Cards, query them |
| `GET`, `PUT`, `DELETE /agent-cards/{organization}/{name}` | Read, update, remove one card |
| `POST /agent-cards/{organization}/{name}/heartbeat` | Heartbeat of an agent |
| `POST /agent-cards/semantic-query` | Find agents for a task |
| `GET /agents/health`, `/agents/health/history`, `/agents/health/stream` | Health of the agents |
| `GET /changes`, `GET`, `POST`, `DELETE /subscriptions` | Change feed and webhook subscriptions |
| `GET /keys` | The registry's public keys |
| `/knowledge-graph/...` | Knowledge graph API |

## Getting started

### Configuration

| File | Contents |
|---|---|
| `etc/conf/server.conf` | Address and port, HTTPS and certificates, signatures, approval, owner isolation |
| `etc/conf/persistence.conf` | Storage mode and database settings |

The container entrypoint writes environment variables into these files: `REGISTRY_IP`, `REGISTRY_PORT` (or `PORT`),
`REGISTRY_ENABLE_HTTPS`, `REGISTRY_FORWARDED_ALLOW_IPS`, `REGISTRY_OWNER__VALIDATION__MODE`, `PERSISTENCE_MODE`, and
`DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USERNAME`, `DB_PASSWORD` for PostgreSQL. Set `TOSSI_REGISTRY_TOKEN` to turn on
write authentication.

### Run

The image runs `serve` by default, and `init` runs the initialization without questions.

Without a container:

```bash
pip install -r requirements.txt
python generate_selfsign_cert.py etc/ssl serverAuth          # development certificates only
python generate_selfsign_cert.py etc/sign_cert dataSigning
python -m agent_registry.init
python -m agent_registry.start
```

## Build from source

```bash
docker build -t tossi-anaf-registry:<version> .
```

Tests:

```bash
pip install -r requirements.txt
python -m pytest tests
```

## Project layout

```text
agent_registry/       server: API, storage, signatures, health, broadcast, CLI, knowledge graph API
common/               configuration, certificates, model access, logging, vector database client, plugins
etc/                  server and storage configuration, systemd unit
bin/                  entrypoint, start, stop and install scripts
registry-center-web/  web front end
tests/                tests
```

## License

Licensed under the Apache License, Version 2.0 (see [LICENSE](LICENSE)). This repository contains code from the A2A-T
Registry Center, Copyright (c) 2026 Huawei Technologies Co., Ltd.; the original notices are kept in the source files
and in [NOTICE](NOTICE). Files written by the TOSSI Foundation carry its copyright line.

## References

| Project | Use in this repository | Licence |
|---|---|---|
| [A2A-T Registry Center](https://github.com/project-openan/registry-center) (OpenAN, Huawei) | Upstream project this repository is based on | Apache-2.0 |
| [A2A Python SDK](https://github.com/a2aproject/a2a-python) (`a2a-sdk`) | Agent Card types | Apache-2.0 |
| [TOSSI ANAF](https://github.com/TOSSI-Foundation/TOSSI-ANAF) | The agents that register here | Apache-2.0 |
| [TOSSI ANAF Orchestration](https://github.com/TOSSI-Foundation/tossi-anaf-orchestration) | Reads the Agent Cards to plan and check workflows | Apache-2.0 |
