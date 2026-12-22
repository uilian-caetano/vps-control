# Estado do projeto

| Campo | Situação |
| --- | --- |
| Versão | 0.1.0 em desenvolvimento |
| Build | 000003 |
| Fase | 01 · Arquitetura e instalador inicial |
| Última atividade | `ping` local implementado e instalação do agente preparada para revisão. |
| Instalador | Preflight validado na VM. Preparação com detecção de colisões e manifesto SHA-256. Ativação e rollback planejados. |
| Agente e aplicação | `ping` do agente implementado por socket Unix. Painel e demais operações planejados. |
| Git e publicação | Fase 01 na branch `feature/debian-preflight`. [Repositório público no GitHub](https://github.com/uilian-caetano/vps-control) |
| Licença | MIT |

## Verificações

Na Fase 00, o snapshot foi criado com a VM desligada. A porta SSH respondeu, a impressão digital do servidor coincidiu com a referência do cliente e a sessão autenticada foi confirmada. O inventário do Debian e a validação de sudo foram concluídos com a saída do mantenedor. O inventário específico permanece em `.local/`. [Relatório da Fase 00](docs/reports/PHASE_00.md)

Na Fase 01, os pacotes base foram verificados no catálogo Debian. O preflight passou na validação de sintaxe, da interface de linha de comando e de cenários simulados. Na VM Debian 13 amd64, o mantenedor conferiu o SHA-256 do script e executou os modos de inspeção e dry-run, ambos com código 0 e sem bloqueios. O dry-run encontrou candidatos no índice APT local para os quatro pacotes base. A falha de confiança TLS no download direto pela VM continua registrada separadamente. [Relatório da Fase 01](docs/reports/PHASE_01.md)

O CI Linux validou o `ping` pelo socket com Python e PHP, a rejeição de UID incorreto e a proteção da preparação contra colisões. As unidades passaram no verificador do systemd e as identidades e permissões foram conferidas numa árvore descartável. [Execução do GitHub Actions](https://github.com/uilian-caetano/vps-control/actions/runs/51122499043)

## Próxima atividade autorizada

Validar a ativação do agente em Debian isolado, confirmar acesso aos repositórios de pacotes e preparar a instalação e recuperação em etapas separadas. A [Fase 02](ROADMAP.md) depende da entrega da Fase 01 e da aprovação do mantenedor.
