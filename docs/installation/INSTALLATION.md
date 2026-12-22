# Instalação

A abertura da Fase 01 entrega a verificação de pré-requisitos do instalador. A execução é destinada a uma máquina Debian 13 e pode ser feita como usuário comum, a partir da raiz de uma cópia revisada do repositório.

```sh
sh installer/debian/preflight.sh --inspect
sh installer/debian/preflight.sh --dry-run
```

- `--inspect` verifica Debian 13, arquitetura, CPU, RAM, swap, espaço e inodes na raiz, portas TCP 80 e 443, caminhos de instalações anteriores, DNS e pacotes já instalados.
- `--dry-run` inclui os candidatos dos pacotes base no índice APT local. O comando consulta o índice existente sem atualizá-lo. A lista cobre Nginx, PHP-FPM, extensão SQLite do PHP e Python. O utilitário de linha de comando SQLite é opcional. [Nginx](https://packages.debian.org/trixie/nginx), [PHP-FPM](https://packages.debian.org/trixie/php8.4-fpm), [PHP SQLite](https://packages.debian.org/trixie/php8.4-sqlite3), [Python](https://packages.debian.org/trixie/python3), [SQLite CLI](https://packages.debian.org/trixie/sqlite3)
- O retorno é `0` sem bloqueios detectados, `1` com bloqueios e `2` para argumentos inválidos.
- Os pisos provisórios do preflight Lite são 900 MiB de RAM visível, 2 GiB livres e ao menos 4096 inodes na raiz. O piso de RAM visível acomoda a memória reservada pelo sistema em uma VM de 1 GiB. Esses pisos serão revisados na homologação.
- As arquiteturas avaliadas pela checagem são `amd64` e `arm64`. A prioridade de validação em VM é `amd64`.
- O teste de DNS verifica resolução de nome. A disponibilidade real dos repositórios será verificada na entrega de instalação. Portas ocupadas e caminhos anteriores interrompem o preflight para revisão.

A instalação automatizada, alterações de serviços, idempotência, rollback e desinstalação serão desenvolvidos e testados em etapas posteriores. Consulte os [perfis](../architecture/RESOURCE_BUDGET.md) e o [guia de SSH](../development/SSH_SETUP.md).
