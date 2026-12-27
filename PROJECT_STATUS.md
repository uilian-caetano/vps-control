# Estado do projeto

| Campo | Situação |
| --- | --- |
| Versão | 0.2.0-alpha.1 |
| Build | 000005 |
| Prioridade | Preview Lite QA para VPS 1 GB / 40 GB |
| Estado | Implementação experimental em branch, homologação pendente |

Instalador para Debian 13 limpo, agente existente, painel de monitoramento somente leitura por túnel SSH, Nginx/PHP-FPM dedicados e autenticação HTTP Basic local. Ver [instalação QA](docs/installation/LITE_QA.md). Sem alteração de DNS, SSH ou firewall. Testes de sintaxe e CLI adicionados; execução CI e instalação na VPS devem ser confirmadas. Login completo, TOTP, HTTPS público, SQLite persistente e administração de hospedagem ficam pendentes. Não é release estável.

## Evidências anteriores (build 000004)



- Preflight com inspeção e dry-run na VM, ambos com código 0. APT atualizou índices e baixou os pacotes base. A instalação de Nginx, PHP-FPM e PDO SQLite foi verificada, com Python já disponível e backup de configuração registrado.
- Agente Python por socket Unix, com `ping` autorizado e rejeição de UID diferente. Instalação, rollback e reinstalação testados com as contas definitivas. O journal confirmou o socket em escuta no boot e a ativação posterior do agente.
- Fluxo Nginx → PHP-FPM → PDO SQLite confirmado por HTTP 200 e leitura após escrita em um banco em memória. O teste usou uma instância temporária do Nginx e preservou as configurações verificadas.
- Na amostra Lite, RAM média estimada de 305,3 MiB em repouso e 306,0 MiB sob 4 req/s. Foram 120 sucessos, p95 de 2,1 ms, sem uso de swap ou novos eventos de OOM.
- GitHub Actions Linux executou os testes de protocolo, colisões, serviços, instalação e rollback. O relatório reúne as evidências e os limites do que foi verificado. [Relatório da Fase 01](docs/reports/PHASE_01.md) · [Validação no GitHub Actions](https://github.com/uilian-caetano/vps-control/actions/runs/51127538148)

## Pendências registradas

- Provisionamento HTTP permanente do painel com pool dedicado e SQLite em arquivo, com migrações e recuperação.
- Diagnóstico do emissor do certificado no acesso HTTPS direto ao GitHub a partir da VM. O acesso aos repositórios APT configurados foi validado separadamente.
- Homologação em outras arquiteturas, em VPS real e sob carga prolongada com a pilha completa do perfil Lite.

