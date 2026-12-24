# Estado do projeto

| Campo | Situação |
| --- | --- |
| Versão | 0.4.0 em desenvolvimento |
| Build | 000032 (desenvolvimento) · ensaio temporário Nginx e PHP-FPM preparado; validação na VM pendente |
| Fase 01 | Encerrada no escopo de arquitetura, agente e instalação inicial validados na VM Debian 13. |
| Fase 02 | Encerrada no escopo DEV. Painel permanente em HTTPS, disparo automático do timer e rollback operacional validados na VM Debian 13. |
| Fase 03 | Etapas 1 a 4 validadas na VM Debian 13 DEV. Dashboard, histórico, monitor local, reboot, rollback e reativação confirmados. Fase encerrada no escopo DEV. |
| Fase 04 | Autorizada e em implementação. Inventário SQLite, rota `/sites`, rascunho e menu nas duas páginas confirmados no DEV. Associação do rascunho à conta verificada validada em cópia temporária na VM. |
| Git e publicação | Desenvolvimento da Fase 04 na branch `feature/sites-dns-tls-php`. |
| Licença | MIT |

## Validações e pendências

A Fase 01 validou o agente, o preflight, o rollback e a integração temporária Nginx → PHP-FPM → SQLite. O ensaio inicial Lite registrou 305,3 MiB de RAM média em repouso e 120 requisições sem falhas sob carga local. [Relatório da Fase 01](docs/reports/PHASE_01.md)

A primeira entrega da Fase 02 inclui site em loopback, pool PHP-FPM dedicado, rota de saúde, migração SQLite e bootstrap CLI serializado. A aplicação preserva os destinos existentes na validação temporária. O CI Debian 13 passou nos testes de rota, pool, criação sem eco, rejeição de nova criação, concorrência e restauração. Na VM do mantenedor, a rota de saúde retornou HTTP 200 pelo pool dedicado, os caminhos privados ficaram sem rota pública e o administrador de teste foi criado com hash Argon2id no SQLite privado. O teste preservou as configurações e os serviços existentes e removeu o ambiente temporário. [Relatório da Fase 02](docs/reports/PHASE_02.md) · [GitHub Actions](https://github.com/uilian-caetano/vps-control/actions/runs/51142186974)

A etapa 2 passou no ensaio da VM Debian 13 com TLS temporário em loopback e banco descartável. Foram verificados o esquema SQLite de sessões, o login, os atributos do cookie, a rotação da sessão, a rejeição de credenciais e CSRF inválidos, o logout e a revogação das demais sessões. As configurações e os serviços existentes foram preservados. O CI Debian 13 também passou no ciclo de sessão e na regressão da Fase 01. [Relatório da Fase 02](docs/reports/PHASE_02.md) · [CI da Fase 02](https://github.com/uilian-caetano/vps-control/actions/runs/51146495777)

O diagnóstico do emissor TLS usado no acesso direto ao GitHub pela VM segue pendente.

A etapa 3 passou na VM Debian 13 com relógio sincronizado e HTTPS temporário. O ensaio confirmou o cadastro TOTP, a rejeição de reutilização simultânea, o uso único dos códigos de recuperação e a recuperação por CLI com revogação de sessões, novo cadastro e auditoria. O ambiente descartável foi removido e as configurações e os serviços existentes foram preservados. [Relatório da Fase 02](docs/reports/PHASE_02.md#etapa-3--totp-e-recuperação-administrativa--build-000007)

A etapa 4 passou na VM para limites por conta, origem e painel e retenção da auditoria por 30 dias. No ensaio HTTPS concorrente, 10 tentativas foram admitidas e 2 bloqueadas para a mesma conta, em 0,28 s. A CLI removeu o evento expirado e preservou o recente. O ambiente temporário foi removido e as configurações e os serviços existentes foram preservados. [Relatório da Fase 02](docs/reports/PHASE_02.md)

A medição Lite de autenticação registrou 342,7 MiB de RAM média em repouso e 370,6 MiB em carga, com pico de 374,8 MiB e sem uso de swap ou ocorrências de OOM. Foram sete logins com TOTP e sete rejeições esperadas, com mediana de 72,0 ms para o login completo. O ensaio mediu o custo Argon2id atual em 30 segundos por cenário. [Medição da autenticação no perfil Lite](docs/reports/PHASE_02.md#medição-da-autenticação-no-perfil-lite-na-vm-debian-13)

Na VM DEV, o `LAST` do systemd confirmou o disparo automático do timer antes do rollback. O ensaio desativou as três unidades dedicadas, reativou o painel e o timer e preservou o arquivo SQLite. O mantenedor confirmou o retorno de `/admin` no Firefox após a reativação. [Encerramento da Fase 02](docs/reports/PHASE_02.md#encerramento)

## Fase 03

O monitor local do build 000018 voltou ativo após reboot: novo ID de boot, timer habilitado e ativo, serviço com saída 0 e HTTPS `ok` recente. O rollback restaurou o dashboard anterior, desativou o timer e preservou o SQLite. A primeira reativação falhou no teste do estado `disabled` do systemd; o build 000019 corrigiu a checagem. A reativação corrigida passou na VM: SHA-256 confirmado, dashboard restaurado, histórico preservado, timer `enabled` e `active`, serviço com `Result=success` e `ExecMainStatus=0`. O cartão visual após a reativação mostrou HTTPS disponível, certificado válido e 13 verificações sem falhas no período selecionado. [Registro](docs/reports/PHASE_03.md#persistência-após-reboot-e-reversão-operacional)

Os seis testes do coletor passaram na VM Debian 13 DEV. A coleta com a conta `vps-control-panel` foi conferida com as fontes do Debian, e o ensaio confirmou a preservação das configurações e dos serviços. Na Etapa 2, os testes locais do histórico passaram no Windows, e o [CI Debian 13](https://github.com/uilian-caetano/vps-control/actions/runs/51202727319) passou na suíte e na gravação direta sem root.

Na VM, os seis testes do histórico passaram, incluindo retenção sintética de sete dias. O timer temporário coletou duas amostras em intervalo de 61 s. A limpeza preservou as configurações e os serviços verificados. [Relatório da Etapa 2](docs/reports/PHASE_03.md#validação-do-histórico-na-vm-debian-13-dev)

Na Etapa 3, o build 000015 resolveu a ausência da biblioteca QR. O instalador verificou o backup da rota e o PHP sem root leu duas amostras com intervalo de 60 s. As verificações de HTTPS, serviços e configurações monitoradas passaram. [Registro da instalação permanente](docs/reports/PHASE_03.md#instalação-permanente-validada-na-vm-debian-13-dev)

A [conferência visual da Etapa 3](docs/reports/PHASE_03.md#conferência-visual-no-firefox) confirmou os quatro gráficos com dados recentes na janela de 1 hora do painel instalado. A tela indicava ausência de alertas ativos.

O mantenedor confirmou a atualização automática. No [ensaio Lite e de persistência](docs/reports/PHASE_03.md#etapa-3-validada-na-vm-debian-13-dev), a RAM média em repouso foi de 352,7 MiB. As 24 consultas HTTPS passaram sem prolongar as sessões. O painel e o coletor voltaram após o reboot, com histórico preservado e intervalo de 61 s entre amostras.

## Próxima atividade

A Etapa 4 passou na VM com RAM média de 352,0 MiB em repouso e 24 consultas HTTPS. O monitor permanente voltou após reboot e passou pelo rollback, pela reativação corrigida e pela conferência visual do cartão. A Fase 03 está encerrada no escopo DEV.

A Fase 04 foi autorizada. O mantenedor informou que ainda não possui domínio público para o teste, então DNS público e Let’s Encrypt dependerão de uma VPS e de um domínio controlado. A primeira entrega contém o [plano](docs/reports/PHASE_04_PLAN.md), a [decisão técnica](docs/decisions/0014-sites-and-domains.md) e modelos locais. O pacote offline passou no SHA-256 e nos três testes na VM, preservando as configurações. A consulta DNS limitada a domínios validados passou em dois testes locais. O staging reversível de dois sites passou nos nove testes da VM, incluindo symlink, com sintaxe Nginx válida e rollback isolado. A política de contas e permissões passou no dry-run duas vezes na VM, com `/etc/passwd` e `/etc/group` preservados. O provisionador root de contas e diretórios passou no [CI Debian 13](https://github.com/uilian-caetano/vps-control/actions/runs/51376680650) e no ensaio da VM. Nesta, o SHA-256 e seis testes passaram; duas contas DEV foram instaladas, a segunda passou por rollback e reativação, e ambas ficaram verificadas. O backup privado foi registrado em `/var/backups/vps-control-sites-000024`; Nginx e PHP-FPM não foram alterados pelo bloco. Não iniciar a Fase 05 sem aprovação.

O build 000025 implementa a migração 005 e o cadastro administrativo de sites como rascunhos no SQLite privado. Testes locais de migração, unicidade, entradas inválidas e regressão da auditoria passaram. O [CI Debian 13](https://github.com/uilian-caetano/vps-control/actions/runs/51381790493) e o ensaio temporário da VM passaram; o SHA-256 confirmou o pacote e o bloco registrou preservação do painel e dos serviços. A inspeção da VM confirmou esquema 4 íntegro, arquivos esperados e destinos livres. O [CI do instalador](https://github.com/uilian-caetano/vps-control/actions/runs/51387384317) passou com backup, migração, recusa de rollback com site cadastrado e reversão sem perda administrativa. A instalação permanente foi tentada na VM e revertida após falha em `/login`, conforme o registro seguinte. Permanecem pendentes DNS/TLS, integração do provisionador, ciclo completo e medição Lite.

Na primeira execução permanente, o backup e a migração passaram, mas `/login` retornou resposta inesperada na verificação HTTPS. O rollback automático restaurou esquema 4 e código anterior, com verificação do painel e do timer aprovada. O build 000026 acrescenta reinício do PHP-FPM após a troca de código/esquema e reativação protegida a partir do backup existente. O [CI Debian 13](https://github.com/uilian-caetano/vps-control/actions/runs/51390363726) passou no ciclo de reativação. A causa exata da primeira resposta HTTP não foi observada.

Na reativação pela VM, o SHA-256 do build 000026 passou, o backup foi conferido, a migração 005 foi aplicada e o painel HTTPS e o timer passaram na verificação. O SQLite ficou no esquema 5 e os serviços ativos. O teste seguinte confirmou banco íntegro e unidades ativas, mas `/sites` respondeu 404. A allowlist Nginx do painel não incluía a nova rota. O build 000027 passou no [CI Debian 13](https://github.com/uilian-caetano/vps-control/actions/runs/51393422135) e foi ativado na VM: SHA-256, sintaxe Nginx e verificação HTTPS da rota passaram, com os serviços ativos. A próxima atividade é conferir `/sites` após login e testar um rascunho. Fase 04 permanece aberta; não iniciar a Fase 05 sem aprovação.

A primeira consulta de leitura do rascunho `fase4a` não encontrou a linha nem domínio associado, embora o esquema 5 permanecesse íntegro. A captura posterior do navegador mostra `/sites` autenticado, com um rascunho cadastrado sob outro identificador. Assim, a consulta não correspondia ao registro exibido; não há evidência de falha na criação. O build 000028 adiciona menu principal nas páginas de visão geral e sites, com teste local de renderização aprovado. As duas primeiras tentativas foram recusadas com segurança por divergência e transcrição incompleta do hash do template. O build 000030 corrigiu o SHA-256. A VM confirmou o pacote offline, a instalação do menu e as verificações HTTPS e de serviços. Capturas posteriores mostram o menu e a indicação da seção atual em `/admin` e `/sites`, com métricas e rascunho visíveis. O clique entre as seções não foi registrado separadamente.

O build 000031 associa um rascunho local à conta de site previamente provisionada. A operação root lê domínio e estado do SQLite privado, verifica identidade e diretórios sob a trava do provisionador e delega à conta sem privilégios do painel somente a transição condicional `draft` → `reserved`. O [CI Debian 13](https://github.com/uilian-caetano/vps-control/actions/runs/51405746959) passou nos testes da associação e nas regressões da Fase 04. Na VM, o pacote offline passou no SHA-256, quatro testes passaram e o bloco confirmou a associação em cópia temporária do banco com a reserva DEV existente. A saída registra preservação do SQLite permanente, dos serviços e das configurações. A associação no banco permanente, a ativação de Nginx/PHP-FPM e a integração via UI continuam pendentes.

O build 000032 prepara um ensaio temporário do virtual host Nginx e do pool PHP-FPM sob a conta DEV já provisionada. O teste usa porta, socket e arquivos em `/run`, confere a resposta HTTP e um arquivo criado sob o UID do site, e compara o estado dos serviços permanentes antes e depois. Ainda faltam o CI Debian 13 e a execução na VM; nenhuma configuração permanente foi ativada.
