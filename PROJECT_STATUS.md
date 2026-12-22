# Estado do projeto

| Campo | Situação |
| --- | --- |
| Versão | 0.1.0 em desenvolvimento |
| Build | 000004 |
| Fase | 01 · Arquitetura e instalador inicial |
| Última atividade | Socket habilitado e ativo na sessão após reboot relatado. O agente já estava ativo antes do ping de teste. |
| Instalador | Preflight, instalação, rollback e reinstalação do agente validados na VM Debian 13. |
| Agente e aplicação | `ping` do agente validado por socket Unix no Debian 13. Painel e demais operações planejados. |
| Git e publicação | Fase 01 na branch `feature/debian-preflight`. [Repositório público no GitHub](https://github.com/uilian-caetano/vps-control) |
| Licença | MIT |

## Verificações

Na Fase 00, o snapshot foi criado com a VM desligada. A porta SSH respondeu, a impressão digital do servidor coincidiu com a referência do cliente e a sessão autenticada foi confirmada. O inventário do Debian e a validação de sudo foram concluídos com a saída do mantenedor. O inventário específico permanece em `.local/`. [Relatório da Fase 00](docs/reports/PHASE_00.md)

Na Fase 01, os pacotes base foram verificados no catálogo Debian. O preflight passou na validação de sintaxe, da interface de linha de comando e de cenários simulados. Na VM Debian 13 amd64, o mantenedor conferiu o SHA-256 do script e executou os modos de inspeção e dry-run, ambos com código 0 e sem bloqueios. O dry-run encontrou candidatos no índice APT local para os quatro pacotes base. A falha de confiança TLS no download direto pela VM continua registrada separadamente. [Relatório da Fase 01](docs/reports/PHASE_01.md)

O CI Linux validou o `ping` pelo socket com Python e PHP, a rejeição de UID incorreto e a proteção da preparação contra colisões. As unidades passaram no verificador do systemd e as identidades e permissões foram conferidas numa árvore descartável. [Execução do GitHub Actions](https://github.com/uilian-caetano/vps-control/actions/runs/51122499043)

O ensaio na VM Debian 13 confirmou ativação sob demanda, socket com modo `0660`, resposta `status: ok` ao UID autorizado e rejeição de outro UID. As unidades e os arquivos temporários foram removidos após o teste. [Relatório da Fase 01](docs/reports/PHASE_01.md)

O CI Linux executou instalação, `ping` com as contas definitivas, rollback e reinstalação com os mesmos IDs. Os testes de colisão verificaram a preservação de configurações. [Execução do GitHub Actions](https://github.com/uilian-caetano/vps-control/actions/runs/51127538148)

Na VM Debian 13, o mantenedor confirmou a instalação com as contas definitivas, o `ping` autorizado, a rejeição de outro UID, o rollback e a reinstalação com os mesmos IDs. As configurações de SSH, Nginx e PHP-FPM verificadas pelo bloco foram preservadas. O agente terminou ativo e o socket habilitado para o boot. [Relatório da Fase 01](docs/reports/PHASE_01.md)

No teste após o reboot relatado, o socket estava `enabled`, `active` e `running`, com o agente já ativo e PID diferente de zero antes do envio do `ping`. A captura contém um único ID de boot. O bloco encerrou antes de enviar o `ping` e a ativação pela primeira conexão após o boot ainda precisa ser demonstrada. [Relatório da Fase 01](docs/reports/PHASE_01.md)

## Próxima atividade autorizada

Consultar o journal e as dependências do systemd para identificar a ativação anterior ao teste. Confirmar o acesso aos repositórios antes de instalar pacotes do painel. A [Fase 02](ROADMAP.md) depende da entrega da Fase 01 e da aprovação do mantenedor.
