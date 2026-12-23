# VPS Control

**Sua VPS. Seus projetos. Seu controle.**

[English](README.en.md)

O VPS Control é um projeto open source gratuito que busca facilitar a hospedagem e a administração de aplicações em servidores Linux. Ele é voltado a desenvolvedores, estudantes e pequenos negócios que desejam administrar a própria infraestrutura e controlar seus dados e custos.

A proposta é reunir, em um painel web leve e transparente, a administração de sites, domínios, DNS, certificados TLS, bancos de dados, arquivos, serviços, tarefas, publicações, backups, migrações e segurança. A meta inicial é compatibilidade com VPS a partir de 1 GB de RAM, com Debian 13 como primeira plataforma priorizada.

A arquitetura prevê Nginx, PHP 8.4 com PHP-FPM, SQLite e um agente Python acessível pelo painel por socket Unix. O projeto prevê serviços opcionais conforme o perfil de instalação. [Arquitetura](docs/architecture/ARCHITECTURE.md)

## Estado do projeto

A versão **0.4.0**, build **000022**, está em desenvolvimento. A Fase 01 entregou o preflight Debian, o `ping` local e a instalação e o rollback do agente. A Fase 02 entregou login HTTPS, TOTP, recuperação administrativa, limites de autenticação e retenção de auditoria. A Fase 03 inclui coleta de métricas, histórico SQLite, dashboard e testes locais de disponibilidade e TLS. Veja o [estado atual](PROJECT_STATUS.md) e o [roadmap](ROADMAP.md).

## Contribuições

Consulte o [guia de desenvolvimento](docs/development/DEVELOPMENT.md), as [orientações de contribuição](CONTRIBUTING.md), o [suporte](SUPPORT.md) e a [política de segurança](SECURITY.md). Mantenha credenciais e dados de ambientes reais fora de relatórios públicos.

Idealização e manutenção por Uilian Caetano. [Licença MIT](LICENSE).
