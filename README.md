# VPS Control

**Sua VPS. Seus projetos. Seu controle.**

[English](README.en.md)

O VPS Control é um projeto open source gratuito que busca facilitar a hospedagem e a administração de aplicações em servidores Linux. Ele é voltado a desenvolvedores, estudantes e pequenos negócios que desejam administrar a própria infraestrutura e controlar seus dados e custos.

A proposta é reunir, em um painel web leve e transparente, a administração de sites, domínios, DNS, certificados TLS, bancos de dados, arquivos, serviços, tarefas, publicações, backups, migrações e segurança. A meta inicial é compatibilidade com VPS a partir de 1 GB de RAM, com Debian 13 como primeira plataforma priorizada.

A arquitetura prevê Nginx, PHP 8.4 com PHP-FPM, SQLite e um agente Python acessível pelo painel por socket Unix. O projeto prevê serviços opcionais conforme o perfil de instalação. [Arquitetura](docs/architecture/ARCHITECTURE.md)

## Estado do projeto

A entrega experimental da [Etapa 1](PROJECT_STATUS.md) está congelada para testes em ambiente QA isolado, conforme decisão do mantenedor. Não é uma release estável nem a implementação integral de todos os módulos. A homologação real e as funcionalidades ainda ausentes estão descritas no [guia de teste QA](docs/installation/QA_TRIAL.md). Consulte [VERSION](VERSION), [BUILD](BUILD) e [CHANGELOG](CHANGELOG.md).

## Instalação via Git — teste QA

Para começar em qualquer terminal Debian 13, siga o [guia passo a passo](docs/installation/INSTALL_GIT.md).

Se não estiver conectado como root, entre com `sudo -i` antes de clonar.

    apt-get update
    apt-get install -y --no-install-recommends git ca-certificates
    git clone --branch feature/lite-qa --single-branch https://github.com/uilian-caetano/vps-control.git
    cd vps-control
    bash install-from-git.sh --check

O diagnóstico não instala nada. Para Debian limpo, após revisão do commit e snapshot, execute `sudo bash install-from-git.sh --install`. O fluxo prepara as ferramentas, empacota o código com dependências Composer e abre o instalador inteligente. Não execute em instalação anterior ou parcial: o instalador também recusa vestígios de sites, backups, contas de serviço e unidades independentes.

## Pacote de desenvolvimento

Em Debian 13 descartável, use um checkout revisado com Git, Composer, PHP 8.4 CLI, Sodium e PDO SQLite. O pacote lê HEAD e ignora alterações locais.

```bash
bash installer/debian/package.sh ./dist
cd dist
sha256sum -c *.sha256
```

A saída deve ser nova. SHA-256 detecta corrupção. Confira a origem do commit antes de confiar no código. Extraia em diretório privado do administrador, com arquivos de root sem escrita por grupo ou terceiros.

- `bash install.sh --qa-status` identifica instalações anteriores, sem modificações.
- `sudo bash install.sh --setup` encadeia preparação e menu interativo em Debian limpo, sem instalar opcionais sem confirmação.
- `bash install.sh --check` inspeciona a máquina. Sem PHP a análise é preliminar.
- `bash install.sh --dry-run 3` simula o modo recomendado. `--dry-run 4 python redis` simula uma seleção.
- `--prepare` exige Debian limpo com índices APT disponíveis, snapshot e confirmação. Instala a base e o agente e mantém mascaradas novas unidades padrão de Nginx e PHP-FPM.
- `--install` abre o menu. O painel usa HTTPS local na porta 18443. Opcionais exigem configuração antes da ativação.
- `--doctor` verifica painel e agente. `--repair` exige o pacote original. `--update` exige build superior e migrações idênticas. `--rollback` recupera o código anterior à última atualização compatível.
- `--uninstall` retira o painel e suas unidades. Preserva agente, pacotes, configurações e dados. `--reinstall` valida e reativa a cópia preservada.

A manutenção exige manifesto e pode interromper o painel. A atualização manual de código não substitui a homologação do agente e das unidades independentes. O atualizador QA verifica CI, revisão e pacote, e pode atualizar o agente e unidades gerenciadas compatíveis; mantenha a revisão de dependências separada. Não use em produção.

## Recuperação do inventário

Em instalações novas, `vps-control-backups.timer` agenda cópia diária do SQLite com teste de restauração e retenção de sete arquivos em `/var/lib/vps-control-backups`. Guarde cópias externas e preserve separadamente `/etc/vps-control-panel/backup.key` e a chave MFA.

Use `php8.4 src/bin/panel-backup.php restore origem.enc destino.sqlite3 chave` com caminhos absolutos, arquivos privados do usuário executor e destino novo em diretório 0700. A restauração remove sessões. Não substitui o banco ativo nem recupera configurações, e-mails ou aplicações.

## Contribuições

Consulte o [guia de desenvolvimento](docs/development/DEVELOPMENT.md), as [orientações de contribuição](CONTRIBUTING.md), o [suporte](SUPPORT.md) e a [política de segurança](SECURITY.md). Mantenha credenciais e dados de ambientes reais fora de relatórios públicos.

Idealização e manutenção por Uilian Caetano. [Licença MIT](LICENSE).
