# Relatório da Fase 00

**Versão** 0.0.1 · **Build** 000001 · **Data** 2026-12-22

## Entrega

Fundação do projeto com pastas reservadas por componente, governança, requisitos, roadmap, arquitetura proposta, documentação bilíngue e licença MIT confirmada. A árvore documentada está no [guia de desenvolvimento](../development/DEVELOPMENT.md). Os arquivos em `.github/` são modelos de contribuição.

## Evidências

- Inspeção do diretório de trabalho e inventário do host por PowerShell.
- Consulta de ferramentas, identidade Git, regras NAT, estado da VM e snapshots por Git, OpenSSH e VirtualBox.
- Verificação TCP do encaminhamento SSH com o cliente de rede do PowerShell.
- Checagem de estrutura, links Markdown, versão/build, exclusões do Git e revisão dos candidatos ao índice por caminhos e padrões de segredos.

O relatório privado registra resultados do virtualizador, SSH e ferramentas do ambiente. O snapshot foi criado com a VM desligada. Depois de iniciá-la, foram verificados o alcance TCP e a identidade do servidor SSH usando a impressão digital anteriormente registrada no cliente. A sessão autenticada foi confirmada no cliente. O mantenedor executou o inventário de leitura da VM Debian 13 pela sessão SSH e confirmou o acesso sudo. Os resultados do ambiente estão registrados localmente.

## Git e publicação

A branch local é `main`. O commit de fundação usa identidade do projeto e endereço reservado para evitar metadados pessoais inferidos pelo Git. A identidade da conta do mantenedor pode ser configurada para os próximos commits depois da autenticação.

O nome pretendido é `vps-control`, em repositório público sob MIT. A descrição proposta é *A lightweight, security-focused and open-source VPS management panel for Linux servers.* Tópicos iniciais sugeridos incluem `vps-management`, `self-hosted`, `hosting-panel`, `debian`, `nginx`, `php`, `python`, `sqlite` e `devops`.

A lista de arquivos candidatos pode ser conferida com `git ls-tree -r --name-only HEAD` após o commit inicial. Ela abrange documentação, modelos de contribuição, configuração genérica do repositório e pastas planejadas. O mantenedor autorizou a publicação inicial. O [repositório público](https://github.com/uilian-caetano/vps-control) recebeu o commit inicial `f25fc25` na branch `main`. O identificador remoto foi conferido com `git ls-remote`. A chave pessoal e o inventário local ficaram fora do Git.

## Próxima entrega proposta

Validar requisitos Debian, registrar decisões do instalador, elaborar preflight e detalhar o contrato do agente sob aprovação da Fase 01.
