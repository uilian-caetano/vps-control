# VPS Control

**Your VPS. Your projects. Your control.**

[Português](README.md)

VPS Control is a free, open-source project that aims to simplify hosting and application management on Linux servers. It is intended for developers, students, and small businesses that want to manage their own infrastructure and control their data and hosting costs.

The project plans to bring sites, domains, DNS, TLS certificates, databases, files, services, scheduled jobs, deployments, backups, migrations, and security into one lightweight web panel. The initial target is a VPS with as little as 1 GB of RAM, with Debian 13 as the first supported platform to validate.

The planned architecture uses Nginx, PHP 8.4 with PHP-FPM, SQLite, and a Python agent that communicates with the panel over a Unix domain socket. Optional services depend on the installation profile. [Architecture (Portuguese)](docs/architecture/ARCHITECTURE.md)

## Project status

The experimental Stage 1 delivery is frozen for isolated QA testing. See [VERSION](VERSION), [BUILD](BUILD), [project status](PROJECT_STATUS.md) and the [QA guide](docs/installation/QA_TRIAL.md). This alpha is not feature-complete or production-ready. Real server validation and unimplemented modules remain tracked. Use the reviewed CI package and inspect existing installations before making any changes.

## Install from Git (experimental QA)

See the [step-by-step guide (Portuguese)](docs/installation/INSTALL_GIT.md). In a private root session (`sudo -i` if needed), clone the development branch, review and pin the commit, and run `bash install-from-git.sh --check`. Only on a clean Debian 13 QA host with a recoverable snapshot, run `sudo bash install-from-git.sh --install` to build the package and start the interactive installer. Do not overwrite an existing installation.

## Contributing

Read the [development guide](docs/development/DEVELOPMENT.md), [contribution guide](CONTRIBUTING.md), [support information](SUPPORT.md), and [security policy](SECURITY.md). Keep credentials and live environment details out of public reports.

Created and maintained by Uilian Caetano. [MIT License](LICENSE).
