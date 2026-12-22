# Estado do projeto

| Campo | Situação |
| --- | --- |
| Versão | 0.1.0 em desenvolvimento |
| Build | 000002 |
| Fase | 01 · Arquitetura e instalador inicial |
| Última atividade | Preflight validado na VM Debian 13 amd64 com código 0 nos dois modos. |
| Instalador | Inspeção e dry-run validados na VM Debian 13 amd64. Instalação e rollback planejados. |
| Agente e aplicação | Contrato inicial documentado. Serviços e painel planejados. |
| Git e publicação | Fase 01 na branch `feature/debian-preflight`. [Repositório público no GitHub](https://github.com/uilian-caetano/vps-control) |
| Licença | MIT |

## Verificações

Na Fase 00, o snapshot foi criado com a VM desligada. A porta SSH respondeu, a impressão digital do servidor coincidiu com a referência do cliente e a sessão autenticada foi confirmada. O inventário do Debian e a validação de sudo foram concluídos com a saída do mantenedor. O inventário específico permanece em `.local/`. [Relatório da Fase 00](docs/reports/PHASE_00.md)

Na Fase 01, os pacotes base foram verificados no catálogo Debian. O preflight passou na validação de sintaxe, da interface de linha de comando e de cenários simulados. Na VM Debian 13 amd64, o mantenedor conferiu o SHA-256 do script e executou os modos de inspeção e dry-run, ambos com código 0 e sem bloqueios. O dry-run encontrou candidatos no índice APT local para os quatro pacotes base. A falha de confiança TLS no download direto pela VM continua registrada separadamente. [Relatório da Fase 01](docs/reports/PHASE_01.md)

## Próxima atividade autorizada

Implementar a operação local `ping` e preparar a instalação inicial com proteção de configurações. A conectividade com os repositórios de pacotes será verificada antes da instalação. A [Fase 02](ROADMAP.md) depende da entrega da Fase 01 e da aprovação do mantenedor.
