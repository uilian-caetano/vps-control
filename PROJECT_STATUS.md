# Estado do projeto

| Campo | Situação |
| --- | --- |
| Versão | 0.1.0 em desenvolvimento |
| Build | 000004 |
| Fase | 01 · Arquitetura e instalador inicial |
| Última atividade | Consumo inicial da base do perfil Lite medido na VM Debian 13, em repouso e sob carga controlada. |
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

O journal confirmou boots distintos. No boot atual, o socket entrou em escuta aos 10,118 s, o agente iniciou cerca de 44 s depois e registrou um `ping` autorizado. O systemd listou o socket como gatilho do serviço. A sequência sustenta a ativação sob demanda, mas a evidência não identifica o programa cliente. [Relatório da Fase 01](docs/reports/PHASE_01.md)

Na VM Debian 13, o teste APT chegou ao fim após atualizar índices em uma pasta temporária. O APT baixou Nginx, PHP-FPM, a extensão SQLite do PHP e Python para `amd64` a partir de `trixie` e `trixie-security`. Após atualizar os índices do sistema, a simulação previu 12 instalações novas, sem remoções ou atualizações. O mantenedor registrou um backup antes da instalação. Nginx, PHP-FPM, a extensão SQLite do PHP e Python ficaram com estado instalado. Os testes de configuração passaram e Nginx, PHP-FPM e o socket do agente ficaram ativos. [Relatório da Fase 01](docs/reports/PHASE_01.md)

Na VM, uma instância temporária do Nginx recebeu HTTP 200 do PHP-FPM existente por FastCGI. O runtime `fpm-fcgi` gravou e leu o valor de teste com PDO SQLite 3.46.1 em memória. O bloco confirmou a preservação das configurações verificadas e dos PIDs de Nginx e PHP-FPM e removeu os arquivos temporários. [Relatório da Fase 01](docs/reports/PHASE_01.md)

Na medição inicial do perfil Lite, a RAM média estimada da VM foi 305,3 MiB em repouso e 306,0 MiB sob carga de 4 requisições por segundo. As 120 requisições passaram, com p95 de 2,1 ms, sem uso de swap ou novos eventos de OOM no intervalo. [Relatório da Fase 01](docs/reports/PHASE_01.md)

## Próxima atividade

Revisar a entrega da Fase 01. A [Fase 02](ROADMAP.md) depende da aprovação do mantenedor.
