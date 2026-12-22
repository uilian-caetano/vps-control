# Estado do projeto

| Campo | Situação |
| --- | --- |
| Versão | 0.1.0 |
| Build | 000004 |
| Fase 01 | Encerrada no escopo de arquitetura, agente e instalação inicial validados em desenvolvimento |
| Fase 02 | Planejamento disponível. Implementação aguardando aprovação do mantenedor. |
| Plataforma validada | VM Debian 13 amd64 com 1 GB de RAM alocada |
| Publicação | Código e documentação no [repositório público](https://github.com/uilian-caetano/vps-control) |
| Licença | MIT |

## Validações consolidadas

- Preflight com inspeção e dry-run na VM, ambos com código 0. APT atualizou índices e baixou os pacotes base. A instalação de Nginx, PHP-FPM e PDO SQLite foi verificada, com Python já disponível e backup de configuração registrado.
- Agente Python por socket Unix, com `ping` autorizado e rejeição de UID diferente. Instalação, rollback e reinstalação testados com as contas definitivas. O journal confirmou o socket em escuta no boot e a ativação posterior do agente.
- Fluxo Nginx → PHP-FPM → PDO SQLite confirmado por HTTP 200 e leitura após escrita em um banco em memória. O teste usou uma instância temporária do Nginx e preservou as configurações verificadas.
- Na amostra Lite, RAM média estimada de 305,3 MiB em repouso e 306,0 MiB sob 4 req/s. Foram 120 sucessos, p95 de 2,1 ms, sem uso de swap ou novos eventos de OOM.
- GitHub Actions Linux executou os testes de protocolo, colisões, serviços, instalação e rollback. O relatório reúne as evidências e os limites do que foi verificado. [Relatório da Fase 01](docs/reports/PHASE_01.md) · [Validação no GitHub Actions](https://github.com/uilian-caetano/vps-control/actions/runs/51127538148)

## Pendências registradas

- Provisionamento HTTP permanente do painel com pool dedicado e SQLite em arquivo, com migrações e recuperação.
- Diagnóstico do emissor do certificado no acesso HTTPS direto ao GitHub a partir da VM. O acesso aos repositórios APT configurados foi validado separadamente.
- Homologação em outras arquiteturas, em VPS real e sob carga prolongada com a pilha completa do perfil Lite.

## Próxima atividade

Revisão do [plano de autenticação e segurança da Fase 02](docs/security/PHASE_02_PLAN.md) pelo mantenedor. A implementação começa após aprovação.
