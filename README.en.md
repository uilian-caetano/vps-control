# VPS Control

**Your VPS. Your projects. Your control.**

[Português](README.md)

VPS Control is a free, open-source project that aims to simplify hosting and application management on Linux servers. It is intended for developers, students, and small businesses that want to manage their own infrastructure and control their data and hosting costs.

The project plans to bring sites, domains, DNS, TLS certificates, databases, files, services, scheduled jobs, deployments, backups, migrations, and security into one lightweight web panel. The initial target is a VPS with as little as 1 GB of RAM, with Debian 13 as the first supported platform to validate.

The planned architecture uses Nginx, PHP 8.4 with PHP-FPM, SQLite, and a Python agent that communicates with the panel over a Unix domain socket. Optional services depend on the installation profile. [Architecture (Portuguese)](docs/architecture/ARCHITECTURE.md)

## Project status

Version **0.3.0**, build **000017**, is in development. Phase 01 delivered the Debian prerequisite check, local agent `ping`, and agent installation with rollback. Phase 02 delivered HTTPS login, TOTP, administrative recovery, authentication rate limits, and audit retention. Phase 03 includes metrics collection, SQLite history, a dashboard and local availability and TLS checks. See the [current status](PROJECT_STATUS.md) and [roadmap](ROADMAP.md).

## Contributing

Read the [development guide](docs/development/DEVELOPMENT.md), [contribution guide](CONTRIBUTING.md), [support information](SUPPORT.md), and [security policy](SECURITY.md). Keep credentials and live environment details out of public reports.

Created and maintained by Uilian Caetano. [MIT License](LICENSE).
