# VPS Control

**Sua VPS. Seus projetos. Seu controle.**

[English](README.en.md)

O VPS Control é um projeto open source gratuito que busca facilitar a hospedagem e a administração de aplicações em servidores Linux. Ele é voltado a desenvolvedores, estudantes e pequenos negócios que desejam administrar a própria infraestrutura e controlar seus dados e custos.

A proposta é reunir, em um painel web leve e transparente, a administração de sites, domínios, DNS, certificados TLS, bancos de dados, arquivos, serviços, tarefas, publicações, backups, migrações e segurança. A meta inicial é compatibilidade com VPS a partir de 1 GB de RAM, com Debian 13 como primeira plataforma priorizada.

A arquitetura prevê Nginx, PHP 8.4 com PHP-FPM, SQLite e um agente Python acessível pelo painel por socket Unix. O projeto prevê serviços opcionais conforme o perfil de instalação. [Arquitetura](docs/architecture/ARCHITECTURE.md)

## Estado do projeto

A preview **0.2.0-alpha.1**, build **000005**, disponibiliza um instalador experimental e dashboard somente leitura, restrito a túnel SSH. Homologação em VPS real pendente. [Guia Lite QA](docs/installation/LITE_QA.md) · [Estado atual](PROJECT_STATUS.md). Não recomendado para produção.

## Contribuições

Consulte o [guia de desenvolvimento](docs/development/DEVELOPMENT.md), as [orientações de contribuição](CONTRIBUTING.md), o [suporte](SUPPORT.md) e a [política de segurança](SECURITY.md). Mantenha credenciais e dados de ambientes reais fora de relatórios públicos.

Idealização e manutenção por Uilian Caetano. [Licença MIT](LICENSE).
