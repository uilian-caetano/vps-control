# Estado do projeto

| Campo | Situação |
| --- | --- |
| Versão | 0.2.0 em desenvolvimento |
| Build | 000009 |
| Fase 01 | Encerrada no escopo de arquitetura, agente e instalação inicial validados na VM Debian 13. |
| Fase 02 | Etapas 1 a 4 validadas em ambiente isolado. Painel permanente, agendamento do timer e acesso HTTPS pelo Firefox validados na VM Debian 13 DEV. |
| Git e publicação | Entrega de desenvolvimento na branch `feature/panel-attempt-limits-audit`. |
| Licença | MIT |

## Validações e pendências

A Fase 01 validou o agente, o preflight, o rollback e a integração temporária Nginx → PHP-FPM → SQLite. O ensaio inicial Lite registrou 305,3 MiB de RAM média em repouso e 120 requisições sem falhas sob carga local. [Relatório da Fase 01](docs/reports/PHASE_01.md)

A primeira entrega da Fase 02 inclui site em loopback, pool PHP-FPM dedicado, rota de saúde, migração SQLite e bootstrap CLI serializado. A aplicação preserva os destinos existentes na validação temporária. O CI Debian 13 passou nos testes de rota, pool, criação sem eco, rejeição de nova criação, concorrência e restauração. Na VM do mantenedor, a rota de saúde retornou HTTP 200 pelo pool dedicado, os caminhos privados ficaram sem rota pública e o administrador de teste foi criado com hash Argon2id no SQLite privado. O teste preservou as configurações e os serviços existentes e removeu o ambiente temporário. [Relatório da Fase 02](docs/reports/PHASE_02.md) · [GitHub Actions](https://github.com/uilian-caetano/vps-control/actions/runs/51142186974)

A etapa 2 passou no ensaio da VM Debian 13 com TLS temporário em loopback e banco descartável. Foram verificados o esquema SQLite de sessões, o login, os atributos do cookie, a rotação da sessão, a rejeição de credenciais e CSRF inválidos, o logout e a revogação das demais sessões. As configurações e os serviços existentes foram preservados. O CI Debian 13 também passou no ciclo de sessão e na regressão da Fase 01. [Relatório da Fase 02](docs/reports/PHASE_02.md) · [CI da Fase 02](https://github.com/uilian-caetano/vps-control/actions/runs/51146495777)

O diagnóstico do emissor TLS usado no acesso direto ao GitHub pela VM segue pendente.

A etapa 3 passou na VM Debian 13 com relógio sincronizado e HTTPS temporário. O ensaio confirmou o cadastro TOTP, a rejeição de reutilização simultânea, o uso único dos códigos de recuperação e a recuperação por CLI com revogação de sessões, novo cadastro e auditoria. O ambiente descartável foi removido e as configurações e os serviços existentes foram preservados. [Relatório da Fase 02](docs/reports/PHASE_02.md#etapa-3--totp-e-recuperação-administrativa--build-000007)

A etapa 4 passou na VM para limites por conta, origem e painel e retenção da auditoria por 30 dias. No ensaio HTTPS concorrente, 10 tentativas foram admitidas e 2 bloqueadas para a mesma conta, em 0,28 s. A CLI removeu o evento expirado e preservou o recente. O ambiente temporário foi removido e as configurações e os serviços existentes foram preservados. [Relatório da Fase 02](docs/reports/PHASE_02.md)

A medição Lite de autenticação registrou 342,7 MiB de RAM média em repouso e 370,6 MiB em carga, com pico de 374,8 MiB e sem uso de swap ou ocorrências de OOM. Foram sete logins com TOTP e sete rejeições esperadas, com mediana de 72,0 ms para o login completo. O ensaio mediu o custo Argon2id atual em 30 segundos por cenário. [Medição da autenticação no perfil Lite](docs/reports/PHASE_02.md#medição-da-autenticação-no-perfil-lite-na-vm-debian-13)

## Próxima atividade

O reparo da configuração de log foi aplicado na VM DEV. A verificação confirmou o painel em HTTPS, a limpeza inicial e o timer habilitado e agendado. A CA e o IP foram validados pelo túnel no Windows. O mantenedor confirmou acesso a `/admin` no Firefox sem aviso de certificado, após importar a CA. Faltam registrar um disparo automático do timer e o teste controlado de desativação e reativação. [Validação do timer e do rollback](docs/installation/INSTALLATION.md#confirmar-o-disparo-do-timer-e-testar-o-rollback)
