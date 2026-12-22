# Estado do projeto

| Campo | Situação |
| --- | --- |
| Versão | 0.2.0 em desenvolvimento |
| Build | 000006 |
| Fase 01 | Encerrada no escopo de arquitetura, agente e instalação inicial validados na VM Debian 13. |
| Fase 02 | Etapa 1 validada na VM. Etapa 2 implementada, com validação na VM pendente. |
| Git e publicação | Entrega de desenvolvimento na branch `feature/panel-auth-sessions`. |
| Licença | MIT |

## Validações e pendências

A Fase 01 validou o agente, o preflight, o rollback e a integração temporária Nginx → PHP-FPM → SQLite. O ensaio inicial Lite registrou 305,3 MiB de RAM média em repouso e 120 requisições sem falhas sob carga local. [Relatório da Fase 01](docs/reports/PHASE_01.md)

A primeira entrega da Fase 02 inclui site em loopback, pool PHP-FPM dedicado, rota de saúde, migração SQLite e bootstrap CLI serializado. A aplicação preserva os destinos existentes na validação temporária. O CI Debian 13 passou nos testes de rota, pool, criação sem eco, rejeição de nova criação, concorrência e restauração. Na VM do mantenedor, a rota de saúde retornou HTTP 200 pelo pool dedicado, os caminhos privados ficaram sem rota pública e o administrador de teste foi criado com hash Argon2id no SQLite privado. O teste preservou as configurações e os serviços existentes e removeu o ambiente temporário. [Relatório da Fase 02](docs/reports/PHASE_02.md) · [GitHub Actions](https://github.com/uilian-caetano/vps-control/actions/runs/51142186974)

Seguem pendentes a ativação permanente do site, a calibração do Argon2id sob concorrência, a validação do HTTPS administrativo e o diagnóstico do emissor TLS usado no acesso direto ao GitHub pela VM.

A etapa 2 inclui login HTTPS, migração SQLite, rotação do identificador, expiração, logout e revogação das demais sessões. O ensaio usa TLS temporário em loopback e banco descartável. O CI Debian 13 passou no ciclo de sessão e a regressão da Fase 01 permaneceu verde. [Relatório da Fase 02](docs/reports/PHASE_02.md) · [CI da Fase 02](https://github.com/uilian-caetano/vps-control/actions/runs/51146495777)

## Próxima atividade

Validar o login e o ciclo das sessões na VM Debian 13. TOTP, recuperação e auditoria entram nas etapas seguintes do [plano da Fase 02](docs/security/PHASE_02_PLAN.md).
