# Roadmap

Cada fase depende da avaliação da entrega anterior e da aprovação do mantenedor. As versões são previsões.

A [Fase 01](docs/reports/PHASE_01.md) foi encerrada na versão 0.1.0, build 000004, no escopo de desenvolvimento. Na [Fase 02](docs/reports/PHASE_02.md), a base do painel, o bootstrap, o login HTTPS, as sessões, o TOTP, a recuperação administrativa, os limites de autenticação e a retenção de auditoria foram validados em ambiente isolado na VM Debian 13.

| Fase | Versão | Entrega |
| --- | --- | --- |
| 00 | 0.0.1 | Organização, inventário, documentação e GitHub |
| 01 | 0.1.0 | Arquitetura e instalador inicial |
| 02 | 0.2.0 | Autenticação e segurança fundamental |
| 03 | 0.3.0 | Dashboard e monitoramento |
| 04 | 0.4.0 | Sites, domínios, DNS, SSL e PHP |
| 05 | 0.5.0 | Arquivos e bancos de dados |
| 06 | 0.6.0 | Backups e restauração |
| 07 | 0.7.0 | Cron Jobs e automações |
| 08 | 0.8.0 | Publicações, atualizações e rollback |
| 09 | 0.9.0 | Central de segurança e firewall |
| 10 | 0.10.0 | Central de migração |
| 11 | 0.11.0 | E-mail e integrações complementares |
| 12 | 1.0.0-alpha.1 | Integração dos módulos |
| 13 | 1.0.0-beta.1 | Testes completos |
| 14 | 1.0.0-rc.1 | Homologação em VPS real |
| 15 | 1.0.0 | Primeira versão estável |

Proteções fundamentais entram na Fase 01. Backup e recuperação mínimos precedem operações destrutivas. Consulte os [critérios de aceitação](docs/requirements/ACCEPTANCE_CRITERIA.md).
