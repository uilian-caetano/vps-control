# Estado do projeto

| Campo | Situação |
| --- | --- |
| Versão | 0.0.1 |
| Build | 000001 |
| Fase | 00 · Preparação |
| Estrutura e documentação | Implementadas e verificadas |
| Aplicação, agente e instalador | Planejados |
| Licença | MIT, confirmada pelo mantenedor |
| Última atividade | Organização e verificação inicial do repositório |
| Git local | Branch `main`. Identidade do commit inicial limitada a essa operação. |
| Publicação | Pendente de conta GitHub e autorização explícita |

## Verificações

A ferramenta do virtualizador identificou a VM em execução e confirmou que a VM ainda está sem snapshot. A porta SSH respondeu via TCP. A autenticação SSH foi autorizada e segue pendente de uma referência confiável da chave do host e de um cliente ou agente compatível com a identidade disponível. O inventário Debian depende dessa validação.

A primeira entrega contém documentação e estrutura. Consulte o [relatório da Fase 00](docs/reports/PHASE_00.md) e o [roadmap](ROADMAP.md). Os resultados específicos do ambiente são locais.

## Próxima atividade

Concluir os itens pendentes da Fase 00. A Fase 01 propõe detalhar o contrato do agente e elaborar o preflight do instalador Debian, mediante aprovação do mantenedor.
