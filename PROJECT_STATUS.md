# Estado do projeto

## Identidade SFTP após releitura do systemd — build 000299

298 SHA 69f6f981ac89c34ed25f4296ab276273f397f8ac aprovada nos oito fluxos CI, atualização automática 09h00 BRT. Ajuste autorizado da fixture de 2 para 1 processo aplicado no painel e comprovado por SSH; outro site inalterado, saúde e HTTPS200, capacidade para backup 554 MiB, disponível 583–600 MiB. Plano ativo ainda recusado: verificação administrativa somente leitura localizou projeção residual de senha da primeira tentativa SFTP em revisão (registro anterior vazio, acesso nunca confirmado). Mantenedor autorizou recuperação exclusiva; fila recusou antes de qualquer rollback, journal reportou comando systemd divergente. Verificações root de projeção exata, daemon, ausência de sessões, política PAM e SSH administrativo passaram; no daemon antigo após atualizações, MainPID e ExecMainPID são idênticos porém ExecStart do systemd 257 tem start/stop n/a, pid=0, code=(null), status=0/0.

299 reconhece unicamente essa representação exata com prova independente de MainPID/ExecMainPID, comando canônico, cgroup/UID/processo e socket kernel antes/depois no worker restrito; demais variantes recusadas. Não acrescenta capacidades, não modifica credenciais nem expõe porta. Regressão negativa e fixture descartável com daemon-reload antes da recuperação real. CI pendente. Após aprovação e instalação, confirmar precondições e repetir uma única vez a recuperação já autorizada, sem mudança no SSH administrativo, e só então retomar o backup. Nenhuma cópia ou restauração real feita ainda.

## Ajuste protegido da concorrência PHP por site — build 000298

297 SHA 139d8cdecccf4b2c5ca9b9229965c4ce5fad7119 aprovada nos oito fluxos CI e instalada automaticamente 08h29 BRT. Plano Python real aprovado; instalação exata autorizada e verificada 08h33, Python 3.13.5/Gunicorn 23/Uvicorn 0.32, quatro unidades globais mascaradas; SSH/painel/teste HTTPS200. Chave de backup inédita criada pelo painel para fixture PHP após plano aprovado; mantenedor confirmou novo snapshot às 08h45. Ensaio local Python recusado por capacidade: três workers PHP e 704 MiB disponíveis exigidos; plano de cópia ativa de 1 MiB recusado, capacidade medida 568–609 MiB vs mínimo 618 MiB. Site permanece online, nenhuma cópia ou restauração realizada.

298 expõe ajuste de concorrência por site PHP ativo em Logs/Configuração PHP, 1 ou 2 processos, confirmação administrativa, geração exata do inventário, modelo canônico preservando logs e conteúdo, lock global, Certbot e conta, sintaxe/reload somente PHP-FPM, diário HTTP atualizado e retorno exato ao pool anterior em falha. O aumento exige a política de memória existente; redução não altera a reserva de segurança nem outros pools. Reutiliza o diário de migração protegido (compatível com registros legados) e recuperação sem replay, sem ampliar privilégios. Ensaio descartável systemd reduz pool de 2 para 1 após já ativar log, preservando Nginx, conteúdo e log; regressões de rollback, variantes e contrato. Mantenedor autorizou apenas reduzir a fixture teste.cdns.dev.br de 2 para 1 após instalação aprovada; nenhum ajuste real efetuado ainda. CI pendente.

## Correção da fila de backup e simulação APT — build 000297

296 SHA 5d9eb2d892e3a5b08b69317ae778d62545f2751a instalada, verificação administrativa somente de leitura em 31/12 às 07h52 BRT: painel e site de teste HTTPS200, zero unidades com falha. Os dois planos de chave expiraram sem criação de chave: journal comprova divergência do grupo do diretório de aposentadoria (root:agente, 0700, criado pelo worker comum) em relação à expectativa root:root do worker dedicado. 297 reconhece unicamente as duas identidades de criação, preserva root:0700, recusa outros grupos/modos/links, não altera dados ou permissões na VPS. APT Debian 13.8 em simulação mostrou quatro upgrades coordenados Python 3.13 e 13 instalações, nenhum pacote removido; o marcador terminal vazio [] no formato real causava recusa da origem. Parser aceita somente esse sufixo vazio, preservando verificação de origem, versão, inventário, escopo e confirmações. Regressões unitárias e ensaio systemd descartável com grupo real e plano de chave; CI pendente. Nenhum pacote instalado, chave criada ou site alterado. Próximo: confirmar CI e instalação automática QA; revisar plano de chave e de dependências com as proteções existentes.

## Registro da homologação e guia de instalação — build 000296

295 SHA 79d8aae71a91b6f4825ac7837985e2e0a88d1bfb aprovada nos oito fluxos CI e instalada automaticamente 21h23 BRT; healthz/login295/teste HTTPS200. Mantenedor confirmou snapshot. Preparação real do armazenamento de backup para o site teste concluída pela fila; chave e backup ainda pendentes. Simulação Python recusada 21h28 pelo diagnóstico específico de origem APT não reconhecida; exige inspeção administrativa somente leitura antes de mudar qualquer política. 296 atualiza o guia experimental de instalação e registro de validação, sem habilitar novas operações nem alterar código/guardas.

## Diagnóstico de simulação APT dos componentes — build 000295

294 SHA 03a7d3f77a505bb3a53760a64ba0b82c78119380 aprovada nos oito fluxos CI e instalada automaticamente 21h08 BRT. Painel autenticado: novo direcionamento de recuperação SFTP confirmado. Worker de backup retorna not-prepared e plano real somente leitura de inicialização para o site teste aprovado, aguardando snapshot/confirmação explícita (não fornecidos). Healthz/login294/teste HTTPS200. Plano Python somente leitura 21h03 recusado com motivo genérico; 295 diferencia falha do comando APT, origem, revisão de runtime, escopo, formato e rechecagem, por códigos fechados, sem projetar exceção/saída ou relaxar política de dependências. CI pendente; nenhuma instalação executada.

## Correção da leitura da versão pelo agente instalado — build 000294

293 SHA 62faf075cce1468c3271ac5ef415392f29629865 aprovada nos seis fluxos CI, instalada automaticamente 20h53 BRT; painel autenticado confirmou, próxima 21h08; healthz/login293/teste HTTPS200. O diagnóstico real de backup mostrou projeção inválida. Revisão do código revelou divergência concreta: agente implantado em /opt/vps-control/agent/server.py, mas a leitura usava parents[2]/BUILD (/opt/BUILD), que não corresponde ao painel em /opt/vps-control-panel/BUILD. 294 seleciona o único caminho instalado explícito, exige arquivo root regular canônico não gravável por terceiros e versão válida, sem procurar fallback; acrescenta teste da montagem exata sob UID não privilegiado no CI. Mantém todos os gates de backup. Também direciona SFTP previamente homologado mas atualmente indisponível à revisão da tentativa de senha, sem reexecutar ensaio nem alterar credenciais. Simulação real Python exclusivamente de leitura solicitada, resultado ainda pendente; nenhum pacote ou snapshot confirmado. CI obrigatório.

## Regressões dos diagnósticos e convergência do ensaio — build 000293

292 recusada por assert PHP legado do texto genérico de indisponibilidade (jobs 163654169405 e 163654193961). Também ocorreu 502 transitório no primeiro probe parental do ensaio após a saída forçada do filho de backup ativo no job163654193975; o outro ensaio systemd passou. 293 exige a nova mensagem específica do agente indisponível mantendo ausência de ações. Nos dois ensaios descartáveis de interrupção, admite 502 apenas como transitório por até 8 s e ainda exige 503 gerenciado exato com identificação e Retry-After antes da recuperação. Nenhum resultado genérico é aceito como prova, nenhum código ou privilégio de produção mudado. VPS 291 preservada.

## Diagnóstico seguro de disponibilidade dos backups — build 000292

291 SHA ab68a153ec702ed29b957e80fb8060d78343ab9a aprovada nos cinco fluxos CI; instalada automaticamente 20h37 BRT. Navegador autenticado confirmou logo CDNS, visão geral com gráficos, Componentes, Backups, Segurança, Configurações e navegação separada. Healthz/login291 com logo e teste HTTPS200. RAM 376/963 MiB, swap 1/954 MiB. Observado na VPS: SFTP por senha pacote instalado mas gate indisponível/revisão; Python inventário preparado, pacote ausente (plano APT recusado); painel backup de site não distingue worker indisponível de revisão. 292 projeta e apresenta apenas razões fechadas e validadas do worker e agente, incluindo estado ausente, desatualizado, versão, preparo parcial e históricos inconclusivos. Sem leitura de chaves, caminhos privados ou exceções no painel. Nenhum gate de mutação relaxado, nenhuma operação real iniciada. CI pendente.


## Homologação HTTPS das páginas separadas — build 000291

290 passou Fase04 e Fases01/03, mas Fase02 real jobs 163645052455 e 163645082624 recusaram assert legado que exigia id=backups na página Visão geral após autenticação. Login HTTPS com logo/CSP, QR, TOTP e cadastro já passaram. 291 atualiza o teste para preservar a verificação de integridade da Visão geral e exige as quatro páginas separadas por HTTPS autenticado, menu ativo, CSP/logo e fechamento completo. Nenhuma regra de autenticação ou aplicação mudou. CI pendente; VPS 289 preservada.

## Design CDNS e navegação por páginas — build 000290

289 SHA ca0b2a4a65f2eddf3bbf584a9ae2f452702249ca aprovada nos seis fluxos CI. Jobs 163638587386 e 163638612878 comprovaram restauração autenticada real de PHP/SQLite, retenção de originais, retomada e recuperação parental após interrupção, preservando recusa de histórico inconclusivo, além da regressão SFTP. VPS 289 instalada automaticamente 20h22 BRT; painel autenticado e healthz/login289/teste HTTPS200 às 20h24. 290 aplica logo original CDNS em rendição otimizada, paleta observada, menu responsivo e páginas separadas para Componentes, Backups, Segurança e Configurações, preservando rotas e operações, CSP restrita e TOTP no login. Candidato CI; se instalado com rollback 289 a restauração PHP ativa passa a ter par compatível. Nenhuma operação real de restauração ou credencial executada. Prova visual real pendente.

## Isolamento dos cenários de homologação — build 000289

288 recusada no CI real Fase04 jobs 163631575097 e 163631601473 antes da restauração, pois o teste anterior deixou propositalmente um journal de backup interrompido na fase quiescing. O inventário real aplicou a fronteira correta, recusando a ação. 289 comprova explicitamente essa recusa e separa, exclusivamente na fixture descartável sem rede, o journal sintético exato, com inode/recibo preservados fora do histórico descartável; a fixture subsequente usa a cópia criptografada anterior sem alteração. Nenhuma regra de produção relaxada e nenhuma operação real executada. CI pendente; VPS 287 preservada.

## Restauração ativa autenticada integrada — build 000288

287 SHA 9c34d83bcae6ead1783ad7b2990c5e44390311e2 aprovada nos sete fluxos CI. Jobs Fase04 163624332736 e 163624364411 comprovaram troca e inversa de escopos PHP ativo, manutenção 503, retomada com inodes originais, e ciclo real SFTP com nome curto. VPS 287 instalada 19h52 BRT; healthz, login e site HTTPS 200 às 19h57; painel autenticado confirmou instalação e próxima busca 20h07. Releases 285 e 287 permitem homologação do nome curto SFTP, sem alteração de acesso real e sem exposição externa. 288 liga o contrato, plano, fila e runtime de restauração ativa PHP com arquivo autenticado, retenção dos originais e proteção de candidato, recuperação parental sem replay e confirmações específicas. Fixture real descartável comprova pipeline com PHP/SQLite, criança e pai, resposta HTTP e recuperação da interrupção após pausa; CI pendente. Gate exige duas releases compatíveis a partir de 288 antes de exibir ação na interface. Nenhum site real restaurado.

## Correção de plano da restauração ativa — build 000287

286 recusada no CI real Fase04 jobs 163622859731 e 163622888228; a unidade e locks nativos subiram e a fixture anterior de backup ativo passou, mas o adapter da troca entregava o plano já normalizado ao contrato que espera os dois campos brutos, recusando antes de qualquer manutenção/troca. 287 corrige preflight do adapter para os dois campos definidos e inclui regressão concreta. Nenhuma permissão, fronteira, serviço real ou lógica de credencial alterados. A VPS permanece na 285 até aprovação de CI.

## Troca protegida de escopos de PHP ativo — build 000286

285 SHA 72a43fe2ce7c46b93540045791a97685a707c295 aprovada nos oito fluxos CI; jobs 163613760234 e 163613796919 provaram o ciclo real de login amigável, FLOCKs do worker, senha/chave, recibo da geração, troca e rollback após listener, revogação e SSH administrativo preservados. Instalação automática 19h37 BRT confirmada no painel autenticado, healthz/login285/teste HTTPS200. 286 prepara a fronteira para restauração de PHP ativo: worker dedicado com tmpfs sem swap, um site selecionado gravável, demais sites e Certbot somente leitura; manutenção 503 real, troca e inversa de escopos por inodes, UID e retomada. Fixture usa material sintético já preparado; CI pendente. Não habilita restauração ativa no painel; falta materialização de cópia autenticada, lançamento/fila e recuperação do pai. Esta release também permite alcançar duas versões compatíveis para login SFTP curto caso instalada com rollback 285. Nenhum acesso real modificado; porta externa fechada.

## Cadastro e transação de login SFTP amigável — build 000285

284 SHA d2f67d6bb96565390c77b2c5212684989f9ad60b aprovada nos sete fluxos CI; jobs 163602093894 e 163602126300 comprovaram tmpfs privado com acesso real por senha/chave, diretório host vazio, credencial canônica preservada, isolamento, revogação e retorno. Instalação automática 19h21 BRT (painel autenticado e healthz/login284/teste HTTPS200). 285 integra coordenador transacional com geração CAS, trava FLOCK nativa, recibo opaco vinculado ao PID do daemon, tmpfs noswap, restauração da geração/senha anterior, bloqueio de exclusão durante revisão; worker e interface mostram login efetivamente confirmado, sem renomear outros sites. A ativação de nome curto exige duas releases compatíveis a partir da 285, e cadastro/troca do próprio site. Teste real descartável com inventário/site DB/release e worker restrito completos, chave, senha, upload, rollback injetado após listener e revogação; CI pendente. Locais 618 site (14skip), 102 SFTP (1skip), 30 protocolo, 27 release (1skip) aprovados; PHP e socket real dependem de CI. Acesso externo continua fechado, sem mudança de credencial/conta real automática.

## Executor privado preparado para o login SFTP curto — build 000284

283 SHA 8bb1e2733a88ada826e092bcef7efe99f913f931 aprovada nos sete fluxos CI. Jobs 163592951589 e 163592978533 comprovaram senha/chave reais, identidade e chroot, ausência da credencial volátil bloqueando o listener, rollback canônico e SSH administrativo preservado. VPS instalada 18h51 BRT (painel autenticado e healthz/login283/teste HTTPS 200). 284 prepara armazenamento CAS root da geração/intenção, prova kernel FLOCKs do worker, release/inventário/arquivos/conta, unidade candidata e wrapper que cria tmpfs privado e valida política efetiva antes do sshd. Testes descartáveis usam a implementação real do tmpfs/bind com apenas guard/material sintético e protocolo real; 97 testes SFTP (1skip), 27 release (1skip) locais aprovados. Empacota código sem ativar unidade nem mudar acessos reais; CI pendente. Próximo: coordenador com rollback comprovado, duas releases compatíveis, worker/UX e teste real de integração.

## Propagação recursiva privada da unidade sintética — build 000283

282 recusada pelos jobs 163591789886 e 163591809362 da Fase04; evidência do push: systemd criou namespace separado, porém com ancestral de mount compartilhado e a proteção recusou antes do listener. 283 faz make-rprivate recursivo exclusivamente após comprovar container descartável, rede lo, cgroup exato e namespace de montagem distinto de PID 1; compara mountinfo do PID 1 antes/depois e recusa qualquer shared/master/propagate_from remanescente. As validações por inode/mount permanecem. Não altera host, acesso real, PAM ou privilégio do worker. QA permanece 281; CI pendente.

## Partida isolada do daemon SFTP — build 000282

281 SHA 69b026d44665e43b4d98e88d4c9902b5917c23b9 aprovada nos sete fluxos disparados; jobs systemd 163579670768 e 163579699142 provaram identidades mínimas, senha/chave, revogação, isolamento e rollback real, SSH administrativo preservado. Instalação automática às 18h36 BRT confirmada no painel autenticado e healthz/login281/teste HTTPS 200. 282 integra geração pura de ativos a partir do registro canônico e testa partida no namespace privado de montagem, verificando ausência de propagação compartilhada, binds com flags somente leitura, correspondência exata dos inodes e credenciais projetadas em tmpfs; falha de startup sem projeção de senha deve recusar listener e preservar os hashes canônicos. Executor apenas da unidade sintética descartável sem rede externa. Sete novos testes puros; CI real pendente. Nenhum alias ou senha real foi alterado. Próximo: integrar registro de nomes por geração e recuperação transacional ao runtime real antes de liberar a interface.

## Projeção mínima de identidade do SFTP — build 000281

280 SHA d962f4400dc346cc2ce3dcf5ad16d999e43cea41 aprovada nos seis fluxos disparados. Jobs systemd 163572899076 e 163572938791 comprovaram /tmp noexec, NSS/UID/GID, senha e chave reais, upload/download, chroot, revogação e retorno ao nome canônico; SSH administrativo preservado. Instalação automática 18h20 BRT confirmada em painel autenticado e healthz/login280/teste HTTPS 200. 281 restringe a projeção de identidade ao root, sshd e sites selecionados, sem dados de outras contas/grupos; shadow/gshadow sintéticos bloqueados sem leitura de hash Unix, prova de conta bloqueada e não expirada via consultas de status. Fixture descartável prova ausência do nome canônico/usuário externo, identidade, política e autenticação; sem alteração do serviço real. Cinco testes puros novos; CI pendente.

## Corrige caminho de askpass no laboratório — build 000280

279 recusada pelo job systemd 163571806663: UID/GID, grupos, sshd -T, identidade host e negociação SSH comprovados; cliente falhou antes de entregar a senha, erro literal ssh_askpass exec(/tmp/.../askpass): Permission denied. A recusa é consistente com noexec em /tmp; 280 registra a flag real do mount na fixture. 280 mantém /tmp protegido e usa apenas helper descartável fixo 0700 no diretório privado da fixture /opt, removido na limpeza. Não altera PAM, credenciais reais, regras de autenticação ou isolamento; CI pendente e build277 segue ativa.

## Diagnóstico do login curto SFTP em fixture — build 000279

278 recusada pelos dois jobs systemd (163564088002/163564109961): projeção NSS, UID/GID, grupos e sshd -T passaram até o primeiro cliente SFTP senha retornar 255; diagnóstico original não preservou a causa. Demais fluxos aprovados. A VPS permanece em 277 (consulta automática 18h05 indisponível, reagendada 18h20; healthz/login277/teste HTTPS 200). 279 registra somente saída limitada do cliente sintético e journal da unidade exata com redação de segredos; não desativa PAM, não altera política, isolamento ou código de produção. CI pendente; 278 não instalada.

## Candidato de nome curto SFTP em namespace separado — build 000278

277 SHA d7377ead588f473f3214a7ecbbf768ec3bbb07a3 aprovada nos sete fluxos disparados; Phase04 jobs 163558114039 e 163558144919 provaram nftables real descartável IPv4/IPv6, identidade kernel, rollback por handle, tabela alheia preservada. Instalou automaticamente às 17h50 BRT; painel autenticado indica instalação verificada e próxima busca 18h05; healthz/login277/teste HTTPS 200 externamente. Sem SSH (PC desligado), nenhuma alteração de firewall no host. 278 adiciona alocação pura de nome amigável, rejeição de colisões e estabilidade de geração, configuração candidata OpenSSH com caminhos canônicos explícitos. Fixture systemd Debian 13 descartável sem rede pública: projeção NSS privada do daemon, shadow sintético bloqueado sem ler shadow host, prova de UID/GID, senha/chave, uploads, isolamento, revogação e retorno ao nome canônico, SSH administrativo inalterado. Sem ativação real nem mudança de username na interface. Sete testes locais e compilação aprovados; CI real pendente.

## Prova transacional do firewall próprio — build 000277

276 SHA 1d503dee0b6a024577fab25d37c17a0356020567 aprovada nos sete fluxos disparados. Phase04 jobs 163544710451 e 163544742061 confirmaram migração PHP interrompida e recuperada, arquivo privado sob UID, retenção e projeção Python limitada à unidade exata. Artefato 18274074912; build 276 instalada automaticamente às 17h34 BRT, confirmada no painel autenticado, nova aba Logs presente e healthz/login/site teste HTTPS 200 às 17h42. PC desligado: sem inspeção SSH nem ativação de logs nos sites existentes. Build 277 acrescenta prova isolada de inventário nft, propriedade vinculada ao kernel, rollback e preservação de tabela alheia; o executor é restrito ao Debian descartável sem rede externa, não há endpoint de mutação do firewall nem alteração na VPS. CI pendente.

## Corrige fixtures de migração de logs — build 000276

A 275 foi recusada na Fase04 e Fase02 push/PR antes da instalação. Fase02 job163540056639 prova falta de SITE_LOG_UNITS no mock de migração 074; a fixture EXDEV também usava mock sem esse par. 276 registra o par nas duas fixtures, verifica adição/remoção como unidades opcionais e amplia diagnóstico limitado somente do container sintético. Serviço de manutenção usa a identidade root/root padrão de unidade de sistema para preservar as capacidades de UID/GID estritamente limitadas; sem ampliar capabilities. CI pendente. A 274 permanece a última instalação confirmada. 17h12 diagnóstico somente de metadados: caetano ativo, Nginx habilitado, sem index.php ou index.html; 403 consistente com ausência de índice, não foi alterado conteúdo.

## Logs privados por site — build 000275

274 SHA 317c194fb2e7961ba922650dce0bcd48f2f0d71f aprovada nos sete fluxos disparados, com prova real EXDEV em mounts distintos e rollback, artefato 18270333880. Instalação automática 17h04 BRT, transação done 268→274, conferida às 17h08:51 com serviços essenciais e timers ativos, zero falhas, worker backup ocioso com sucesso, healthz/login e teste HTTPS 200. A URL caetano respondeu 403; não é prova de publicação funcional e exige verificação separada. 275 integra pasta privada log por site, PHP sem exibição pública de erros, migração exata e recuperável, projeção limitada de erros Python, leitura no painel e retenção. Os logs não entram em backup/restauração. Testes locais e CI real descartável separados; não foi alterado conteúdo de site, senha SFTP, certificado ou firewall real nesta entrega. CI pendente e QA apenas. Próxima: homologar a build, investigar acesso 403 e continuar instalação/recursos e checklist final.

## Inventário e verificação de recuperação de backup — build 000256

255 SHA 00e812d110aeb8b48ac3ca50c8d1e0c652506288 aprovada em oito fluxos, Fase04 push52777979131/job163359270890 confirmou sysusers descartável, armazenamento privado, prontidão review/not-prepared/prepared e fila protegida, além do teste de interface PHP. Artefato18251334386 verificado diretamente na VPS, instalação automática12h25:13 BRT journal done 254→255. SSH leitura12h26:25 quatro serviços e dois timers ativos, worker loaded/inactive Result=success, zero falhas, projeção 255 not-prepared root:vps-control-agent 0640 e consulta real sob UID agente not-prepared; healthz/login255/site HTTPS200. Nenhuma conta ou chave criada na VPS. 256 lista recibos/metadados de cópias da geração exata do site reservado (10 por página), declara conteúdo ainda não verificado. Plano de verificação vincula arquivo/recibo/chave/UID/release/cgroup, confirmação snapshot/TOTP e stage autenticado limpo, preservando site e ciphertext. Fase04 inclui teste real de listagem e ensaio de recuperação dedicado, serviços/travas/release sintéticos explícitos. Restauração final ainda separada e não habilitada. CI pendente.

## Aba Backups e prontidão do worker — build 000255

254 SHA ac63ab55744ed8b7a04edf8de7d003312d5ce9cf aprovada nos oito fluxos, Fase04 push52775617895/job163351291503 confirma unidade dedicada real em estado ocioso, preservação de ação comum, recusa segura de plano sem inventário, resultado root protegido, aposentadoria e interrupção sem replay. Artefato18252175381 verificado diretamente na VPS; instalação automática 12h10:03 BRT, journal done 253→254, SSH 12h10:26 quatro serviços e dois timers ativos, backup timer habilitado, serviço oneshot carregado Result=success/inactive, zero falhas; últimas três execuções ociosas bem-sucedidas, healthz/login254/site HTTPS200. Nenhum preparo de conta, chave, site ou firewall alterado. 255 projeta prontidão root/agent sem ler chaves ou arquivos, build atual e janela 45s; revisão/ausência bloqueia operações. Aba Backups separada com plano para preparo inicial e chave, cópia 1–32MiB de site reservado inativo, prova de sessão e identidade, snapshot e TOTP no apply, GET automático. Histórico de setup exige recibo inicial completo, não adota estado manual/partial. CI descartável testa sysusers e status review/não preparado/preparado e contratos PHP; sem configuração real na VPS. Sites publicados, restauração final e exportação ainda não liberados.

## Worker dedicado, preparo e despacho protegido de backup — build 000254

253 SHA 731aa996c636e6267432b83dad73aae0860390c7 aprovada em sete fluxos, Fase04 push52773312937/job163343344890 comprova transação real descartável com swap ativa, cópia cifrada PHP/SQLite, restore candidato verificado sob UID, staging limpo e journal protegido. Artefato18249074703 verificado na VPS, instalação automática 11h54:41 BRT, journal done 252→253, SSH 11h56:54 quatro serviços e timer firewall ativos, zero falhas, projeção not-configured; healthz/login253/site HTTPS200. 254 integra worker dedicado, par de unidade/timer com migração/rollback explícito, despacho exclusivo compartilhado com hospedagem, marcador de root anterior à operação, leitura de pedido validado, aposentadoria por rename no mesmo mount da fila com FD de diretório fixado e recibo root independente, substituição preservada/revisão sem replay. Preparo inicial de conta/armazenamento e criação de chave em etapa dedicada exigem planos exatos, snapshot/TOTP pessoal e duas builds compatíveis; nenhum preparo executado. Fila pública de backup permanece bloqueada até prova de prontidão e integração da interface. CI adiciona ensaio descarte da unidade real: idle, ação comum preservada, plano recusado sem inventário de produção e interrupção sem replay; somente fixture. Nenhuma exclusão de domínio, mudança de firewall, ativação de bancos ou pacote.

## Backup e restauração em cgroup dedicado — build 000253

252 SHA b735d328720a4ee00b21d6f9aaaebbb8b3133802 aprovada nos seis fluxos; Fase04 push52769624981/job163330775272 comprovou NNP1, capacidades exatas c3, UID separado, mount tmpfs noswap, controladores somente leitura, zero swap/zswap no serviço, 8MiB de shmem contabilizados e swap ativa no host descartável. Artefato18248043666 verificado na VPS e instalação automática 11h39:33 BRT (journal done 249→252), SSH leitura 11h44:34 quatro serviços essenciais e timer firewall ativos, zero falhas, projeção not-configured; healthz/login252 e teste HTTPS200. 253 integra isolamento explícito no coordenador de backup reservado, fingerprint de política estável, identidade do mount por job, checagem dos filhos antes/ao longo da captura e restauração, prazo compartilhado 120s + limpeza 45s; modo legado continua recusando swap. CI adiciona transação real descartável systemd com duas contas, PHP/SQLite, chave gerada em cgroup protegido, cópia cifrada e staging de restauração confirmada por UID, cleanup e journal; serviços/inventário/travas permanecem sintéticos declarados. CAP_KILL limitado à fixture real para cancelar o filho de outro UID, prova de caps exatas e NNP mantida. Não há endpoint nem worker de produção instalado. CI pendente.

## Identidade efetiva do coordenador da fixture — build 000252

251 SHA 5c6590d0074bfb8e32f678d711c1f6c1514586cd recusada na Fase04 real (push52768934201/job163328423906), diagnóstico explícito setuid EPERM após setgroups/setgid. Relato primário systemd #44778 (https://github.com/systemd/systemd/issues/44778) descreve perda de CAP_SETUID quando User=root explícito e NNP em serviço semelhante Debian 13; hipótese para nossa fixture, não causa ainda comprovada. 252 usa identidade padrão de unidade systemd de sistema (root), exige UID/GID real, efetivo e salvo 0, CapEff/Prm/Bnd exatamente 0xc3 (CHOWN,DAC_OVERRIDE,SETGID,SETUID), Inh/Amb zero e NNP 1. Preserva todas as restrições e prova de UID do filho; nenhuma ampliação de capacidade, somente fixture descartável. CI pendente; 251 não será instalada.

## Diagnóstico de transição de UID na fixture — build 000251

250 SHA 77b16a9b0d29c34fe81e662d8dba66ef9b21edcf recusada pela Fase04 systemd real (push52767624740/job163323940126): prova inicial de cgroup, montagem, identidade e recusa de escrita passou até subprocess.Popen, que recusou com EPERM sem indicar syscall. Demais jobs Fase04 e Fases01/02/03 aprovados. 251 usa fork ordinário explícito na fixture sintética monothread, transição setgroups/setgid/setuid/exec fixa, prova identidade, zero grupos, CapEff zero e NoNewPrivs no filho; diagnóstico distingue passo exato. Nenhuma ampliação de capacidade ou remoção de isolamento. CI pendente; 250 não será instalada.

## Isolamento de memória do backup de sites — build 000250

249 SHA 9bf656de0941c493989b84700400f0427a049fe8 aprovada em quatro PR e dois push, instalada automaticamente às 11h09:12 BRT em QA (journal 615181e3-4783-424f-b984-08f035f06b5a concluído 248→249; artefato 18245934199). SSH somente leitura às 11h12:34: quatro serviços essenciais ativos, zero falhas, firewall-status.timer habilitado/ativo, projeção not-configured atualizada. Healthz/login249 e HTTPS do site teste retornaram 200 externamente. Não houve alteração de regras de firewall. Build 250 prepara prova de cgroup e tmpfs noswap privado, memória contabilizada de processo sob UID separado (8 MiB sintéticos), controladores somente leitura, sem delegação. O ensaio é exclusivamente descartável Debian systemd, sem habilitar backup de site real. Swap da VPS mantida; teste com swap do host só pode ser declarado se a saída comprovar. CI e instalação de 250 pendentes.

## Origem de módulos de atualização e migração de unidade firewall - build 000249

248 SHA 01fb3b18bd1d3c46da7385010bb7d544ead8549d aprovada em quatro PR/três push; Fase04 push52762922781/job163307980228 comprovou firewall somente leitura e MariaDB dedicado real com duas contas isoladas, acesso cruzado recusado e sem TCP. Artefato18246053546 verificado em memória na VPS e instalação automática 10h54:04 BRT, journal done 243→248, quatro serviços ativos zero falhas, healthz/login248/site de teste HTTPS200. Timer firewall ainda não registrado na VPS: código do atualizador pré-importa release_compatibility que carrega panel_release ativo; sys.path sozinho não substitui cache. 249 carrega fontes exatas nomeadas do pacote aprovado em escopo restaurável, sem pycache, teste regressivo de módulo antigo em cache; a release ativa 248 já conhece migração do par firewall para próxima atualização. Ensaio cgroup noswap separado para a build seguinte, para não bloquear a correção do diagnóstico firewall. CI e instalação 249 pendentes.

## Permissões explícitas do MariaDB dedicado - build 000248

247 SHA 26942c90b10b3190962fb139be8257e144135783 recusada na Fase04 real (push52762521817/job163306618327): superou prova D-Bus, PID recusado por metadados inseguros (modo exato não registrado). Documentação oficial MariaDB confirma modo padrão de arquivos 0660 e variável UMASK para modo explícito (https://mariadb.com/docs/server/server-management/starting-and-stopping-mariadb/specifying-permissions-for-schema-data-directories-and-tables). 248 fixa somente UMASK=0640 no serviço, prova ambiente exato e mantém recusa de PID gravável por grupo/outros; diagnóstico de metadados sintéticos se necessário. Não altera permissões de arquivos existentes nem flexibiliza sandbox. CI pendente, 247 não instalada.

## Prova tipada de ambiente systemd MariaDB - build 000247

246 SHA d68f19056297650fddc17e86995364101f31cf5a recusada na Fase04 systemd real (push52762177262/job163305444022): todas as propriedades solicitadas presentes exceto EnvironmentFiles, mesmo com --all. Serviço ativo, socket privado, limite 350 MiB, AF_UNIX e caminho de unidade exatos; não afirmar prova de ambiente ausente. 247 exige D-Bus tipado a(sb) 0 em consulta fixa do objeto Service, recusa arquivo de ambiente, tipo/array divergentes e ausência de qualquer outra propriedade; não aceita ausência como prova. Testes locais incluem propriedade omitida e array vazio/errado, CI integral pendente. 246 não instalada.

## Prova exata das propriedades systemd MariaDB - build 000246

245 SHA 76f67416ba680699c37583d30d261e28cc77db82 aprovou Fase02, Fase01, Fase03 e jobs Debian, bancos e firewall da Fase04. Fase04 systemd real (push52760577610/job163299994113) confirmou firewall, MariaDB iniciou e respondeu pelo socket privado, porta 0, desligamento limpo e pico 233,9 MiB; prova de propriedades incompleta recusou homologação. 246 inclui --all para exigir inclusive propriedades vazias (sem presumir ausência de drop-in ou ambiente), teste recusa omissões/duplicados e diagnóstico limitado em fixture; sem relaxar isolamento. SSH leitura 10h40:52 confirmou 243 ativa, quatro serviços ativos, zero falhas, atualização automática permanece habilitada e reagendada 10h53:32, check_failed antes de tentativa. 245 não instalada. CI integral pendente.

## Corrige prova systemd real MariaDB e migração legada - build 000245

244 SHA f5fff366d50955b23cee4faf7db1fd63932c1cc7 recusada na Fase02 (push52759920910/job163297784531: fixture 000074 não incluiu FIREWALL_STATUS_UNITS) e Fase04 (push52759921009/job163297785814: serviço MariaDB herdou PID /run/mysqld/mysqld.pid, protegido somente leitura). Demais jobs Fase04 Debian/restauração, bancos descartáveis e firewall namespace passaram; status firewall real passou antes do MariaDB. Mantém isolamento: PID no runtime específico, prova PID/UID/GID e MainPID, sem ampliar escrita; fixture legada inclui os dois pares e verifica rollback. CI obrigatório, 244 não será instalada.

## Diagnóstico firewall, MariaDB isolado e preparação de restauração - build 000244

Integra três trabalhos preparados separadamente, sem alterar VPS ainda. Diagnóstico dedicado firewall somente leitura, tabela CDNS/estado/idade, sem regras de terceiros ou alteração de SSH/8443; proteção de endereços da Cloudflare por prefixos e recusa de origem não comprovada. Fluxo MariaDB host e tenant via planos exatos com HMAC/fingerprint, snapshot/TOTP, reserva 350MiB, mínimo 1800MiB verificado antes de qualquer mutador; Lite mantém SQLite. Socket local, não TCP; limite de tempo compartilhado com reserva de recuperação no worker, falha inconclusiva preserva dados. Restauração candidata autenticada: cifra/manifesto/UID/inode, stage privado, contrato reversível de escopos reservados sem troca real/endpoint. CI descartável ampliado com fixture Debian13 systemd PID1 rede isolada para unidade firewall de leitura e serviço MariaDB/socket/tenants reais; ainda não executado localmente. Testes locais 492 sites (14 skips), 21 release (1 skip), 35 protocolo/conexão, 27 atualizador (4 skips). PHP e systemd real obrigatórios no CI. CI e instalação deste build pendentes; sem firewall mutável, restauração live ou ativação MariaDB na VPS Lite.

## Atualização automática: pacote único e pré-checagem sem mutação - build 000243

242 SHA d6ec466cbda19a38a64ef530ceaa2a1289c41cad aprovado em quatro PR e três push às 08h16. Fase04 push52738136610/job163224302651: transação real, limpeza UID, publicação sem sobrescrever, colisão preserva ciphertext, prova de serviços sintética explicitada. Artefato 18236341127 baixado e verificado em memória diretamente na VPS; 239 ainda ativa às 08h27; reativação TOTP confirmada 09h53. Build 242 instalada automaticamente às 10h08 BRT: journal done (239→242), quatro serviços essenciais ativos, nenhum serviço falho, healthz/login e site de teste HTTPS 200 (confirmação externa 10h09). Próxima verificação automática 10h23. A 243 evita o segundo download do artefato entre busca e instalação: conserva pacote verificado em memória no mesmo processo, revalida metadados exatos CI/artefato antes de registrar tentativa, recusa mudança de pacote/agenda/fila, e mantém espera em falha antes de tentativa. Consulta inconclusiva não declara build atualizada. Falha após tentativa ou interrupção continua bloqueando sem replay; nenhuma alteração na autorização ou TOTP. Testes locais 27 de atualização (4 skips), 473 sites (13 skips), 19 release (1 skip) aprovados. Não afirma causa específica da falha 241; corrige uma classe de corrida do download duplicado observada no código. CI quatro PR e dois push aprovados às 10h14 (SHA cf8fffb904735540c64c4b5e14225d73e7ca7365); artefato 18243892111 verificado em memória na VPS. Instalação automática 10h23:33 BRT, journal done 242→243, quatro serviços essenciais ativos e zero falhas, conferência externa healthz/login243 e teste HTTPS200 às 10h26. Próxima verificação automática 10h38:20.

## Adaptador root transacional para backup de site reservado - build 000242

241 SHA a2929a7afbefa72690407f68791aa8e171f1e5bc, quatro PR e dois push aprovados; Fase04 push52727867078/job163189630618 comprovou pipeline candidato root e UID cifrador distinto, descritor somente leitura, manifesto selado e SHA. 242 integra adaptador root de plano/aplicação somente para site reservado inativo, duas releases compatíveis, travas comuns, identidade/chave previamente provisionada, capacidade, tmpfs sem swap, pasta privada e journal. Limpeza sob UID do site e publicação atômica sem sobrescrever; resultado incerto conserva ciphertext e sinaliza revisão. CI descartável exercita transação com processo real, limpeza e colisão, com evidência de serviços sintética declarada. Não ativa recursos, não cria chave real, não inclui endpoint de painel nem backup/restore de site publicado. Testes locais finais: 473 (13 skips) e 19 release (1 skip). SSH de leitura às 08h10 de 30/12 confirmou 239 ativa, quatro serviços essenciais ativos, nenhum serviço falho, 615 MiB RAM disponível, 35 GiB disco livre e swap 953 MiB ativa; não desabilitar swap para admitir backup. Estado automático bloqueado desde 07h14: última tentativa 241, diretório de trabalho vazio, sem pacote nem journal de instalação; transação anterior 239 concluída. Consulta via credencial já autorizada verificou em memória aprovação, artefato 18231580946 e pacote 241 integral às 08h11, sem escrever na VPS. Causa específica da falha anterior não registrada. 242 pode superseder 241 no ramo QA após aprovação integral; reativação automática exige confirmação TOTP pessoal, nunca replay da revisão anterior. Em 08h06 mantenedor adiou validações funcionais para checklist único final.

## Corrige a preparação de código da fixture do pipeline - build 000241

240 SHA 3eab99b393de83abba91d92bdec94ba6194748ec recusada na Fase04 PR/push (push52727509043/job163188396983), pois a prova de proprietário root recusou caminho do checkout GitHub montado no container. Não foi instalada. 241 copia exclusivamente fontes do repositório para árvore descartável root 0755/0644 e executa a mesma prova estrita de instalação no teste, sem afrouxar código produtivo. CI pendente; nenhum site, backup, pacote ou firewall real alterado.

## Pipeline candidato de backup sob UIDs independentes - build 000240

239 SHA 55d2b46d484fae6edb379d3757f23363b5e5576c, quatro PR/três push aprovados; ativa às 07h07 BRT, login Build 239, healthz e teste HTTPS 200. Fase04 push52725129865/job163180407451 comprovou cancelamento real, ZIP/UID cifrador separado e manifesto selado. 240 integra o pipeline candidato root: lançamento fixo de filhos com limites, dois UIDs independentes monitorados, estágio a partir de fronteira reservada, prova de prontidão, criptografia por descritor, releitura do ciphertext somente leitura, verificação sem plaintext, memfd selado limitado e verificação de manifesto por UID do site. Coordenador root recebe apenas recibos e hash do ciphertext. CI descartável testa o pipeline real de candidato. Integração à transação root com travas, admissão de tmpfs, limpeza de staging e publicação ainda pendentes; não há endpoint nem ação sobre sites/chaves/firewall reais.

## Corrige execução isolada do produtor de backup - build 000239

238 SHA 5c411606b9948c6cca7a1adbd63dba1d23478733 recusada no CI Fase04 PR/push (push52723537410/job163175021705): filho produtor falhou; reprodução local via python -I -B confirmou ModuleNotFoundError em módulo irmão. 237 permaneceu ativa às 06h55, healthz e site HTTPS 200. 239 resolve imports somente no caminho irmão instalado e adiciona recibo positivo de prontidão antes da autorização por pipe, para provar que o cancelamento não foi falha de inicialização. Teste direto da entrada -I -B e ensaio Debian revisados; nenhum relaxamento de segurança ou alteração em recursos da VPS.

## Processo produtor de backup isolado por UID - build 000238

237 SHA f26179c99706d264dfb514cb925f65a0833de2d0, quatro PR e três push aprovados; ativa em 30/12 às 06h40 BRT (login Build 237, healthz e teste HTTPS 200). 238 acrescenta produtor fixo de captura e ZIP por UID de site reservado, handshake de autorização temporária por pipe, cancelamento por EOF, recibo limitado por descritor e verificação da guarda durante a escrita/cópia. CI descartável ensaia conta provisionada real: cancelamento sem saída, identidade PID/starttime, pipe direto para cifra com UID independente e chave privada por FD, envelope autenticado, verificação sem plaintext e manifesto em memfd selado por UID do site. Ainda sem coordenador root produtivo, quiescência real, autorização, publicação ou restauração final. Nenhum site/backup/firewall/pacote real alterado.

## Serviço MariaDB independente com estoque bloqueado - build 000237

236 SHA f66776f24062fbded60f0b7629d627b9fd5a13b4, quatro PR e três push aprovados; ativa em 30/12 às 06h21 BRT (login Build 236, healthz e teste HTTPS 200). Fase04 push52717039971/job163153165396 confirmou UID cifrador distinto com chave somente em FD, recusa de acesso ao caminho e duas criações SQL descartáveis journaled, PDO/Redis e recusa cruzada. 237 substitui o futuro plano de desmascarar unidade do fornecedor por unidade independente vps-control-mariadb.service e socket dedicado, mantendo serviço/socket de estoque mascarados. ExecStart fixo sem flags dinâmicos, usuário mysql, limite 350MiB, somente AF_UNIX, isolamento de filesystem; prova de pacote antes/depois exclui apenas candidato exato. Adaptador root de planejamento e ativação com dois releases compatíveis, capacidade mínima 1800MiB, recibo APT original, travas, journal, prova efetiva SQL/unidade e reserva; rollback só candidato comprovado, preserva dados persistentes, marca revisão se recibo original mudou. CI ensaia sintaxe systemd e opções efetivas em pacote descartável sem iniciar serviço real. Nenhum serviço, tenant, chave, backup ou firewall da VPS alterado; Lite não pode ativar. 464 testes de sites (13 skips), 19 release (1 skip) locais aprovados; CI e teste systemd em host real pendentes, sem endpoint de painel.

## Chave de backup por geração e criação transacional de tenant MariaDB - build 000236

235 SHA 2a010b6c3f81377d56555c784db647519dd2c597, quatro PR e três push aprovados; ativa em 30/12 às 06h00 BRT (login Build 235, healthz e teste HTTPS 200). Fase04 push52714169283/job163143503443 confirmou pacote MariaDB real somente leitura, recibo de fixture e testes PDO/Redis por UID. 236 prepara chave aleatória privada root por identidade de geração de site, abertura somente leitura após prova de identidade da chave e UID cifrador independente, sem gravação real na VPS; ensaio Debian descartável passa descritor, não revela chave e nega caminho ao UID do site/cifra. Acrescenta adaptador root de criação de tenant somente em host previamente comprovado, com travas, plano exato, três DDL fixas journaled, inventário por etapa/contrato de grants e commit de marcador. Em falha preserva todos os dados SQL para revisão, sem DROP automático. CI ensaia transação com SQL real descartável. Nenhuma ativação MariaDB, backup real, chave, firewall, alteração de serviço ou tenant da VPS. 461 testes de sites (13 skips), 19 release (1 skip) locais aprovados; CI pendente. Adaptador do host, interface/worker e backup/restauração finais pendentes.

## Correção da leitura de inventário de pacotes MariaDB - build 000235

234 SHA d98707b71c214af990bd9d4b46cef0320d0b5a85 rejeitada em Fase04 PR/push, push52713774399/job163142201223: parser de dpkg-query -L de vários pacotes recusou saída que não era caminho. Não foi instalada. 235 consulta cada pacote separadamente, mantém recusa de entradas desconhecidas e acrescenta prova estrita do debian.cnf legado gerado pelo postinst: root 0600, tamanho limitado, somente dois grupos locais com host localhost/user root, nenhuma senha ou include. Referência Debian #1056395; CI real irá identificar proprietário dos arquivos apenas no ambiente descartável em caso de falha. Nenhuma alteração em configuração, banco ou serviço da VPS.

## Ativos exclusivos e prova de pacote MariaDB - build 000234

233 SHA 468ff02ace0b13cd726d8ab33c2a8be763cc97eb, quatro PR e três push aprovados; ativa em 30/12 às 05h40 BRT (login Build 233, healthz e teste HTTPS 200). Fase04 push52710043711/job163129740721 comprovou UID real descartável, identidade PID/starttime, recusa de segundo processo e estado ocioso. 234 prepara ativos fixos de configuração, drop-in e marcador MariaDB, com criação exclusiva, recibos inode/dispositivo/modo e rollback condicionado à prova de interrupção; preserva diretórios prévios e dados persistentes. Prova somente leitura da configuração original do pacote, árvore limitada, links Debian conhecidos, arquivos registrados, SHA e metadados; CI ensaia pacote Debian real descartável, sem iniciar serviço global. 452 testes de sites (13 skips) e 19 release (1 skip) locais passaram. Admissão mínima 1800MiB; nenhuma ativação MariaDB na VPS Lite, nenhuma alteração em serviço, banco, firewall ou backup de site real. Adaptador host/tenant e CI pendentes.

## Transação de backup e prova de processos por UID - build 000233

232 SHA d884499c73483d5cb6212cc02df4acaccb51496f, quatro PR e três push aprovados; ativa em 30/12 às 05h15 BRT (login Build 232, healthz e teste HTTPS 200). Fase02 push52705424247/job163114604310 comprovou captura descartável por UID, SQLite API, diretórios vazios, arquivo e envelope, verificação e staging privado. 233 prepara contrato transacional de backup com identidade exata, reserva, chave separada, journal e prova da retomada dos serviços; não publica até verificar arquivo e retirar staging privado. Resultado incerto preserva ciphertext para revisão. Prova root somente leitura para site reservado inativo exige manifesto, identidade, ausência de runtime e mounts, UID e instante inicial do processo; exige travas compartilhadas do futuro adaptador. CI exercita processos reais em conta descartável. Nenhum site vivo, chave, backup ou firewall alterado. Adaptador de quiescência/retomada dos sites ativos e worker dedicado pendentes.

## Captura UID de origem comprovadamente quiescente e diretórios vazios - build 000232

231 SHA 48604bc0df5f8ff76671e287d1ae0e8c15064002, quatro PR e um push CI aprovado, atualização automática autenticada confirmada às 04h42 BRT (Build 231, próxima busca 04h57, healthz/login/teste HTTPS 200). Fase02 push52703692867/job163108942964 comprovou arquivo ZIP sob UID, PHP/libsodium em pipe por FD3, verificação sem plaintext, memfd selado, staging e consulta SQLite; truncamento recusado. 232 acrescenta captura de origem já quiescente sob UID, escopos fixos, descritores sem links, limites de arquivos/diretórios/bytes, metadata estável, SQLite via API e validação de páginas antes de alocar. Recusa WAL/SHM/journal e bancos não identificados até recuperação separada; só exclui venv mediante prova independente. Manifesto v2 registra diretórios vazios, pais explícitos, permite site sem arquivos, mantém leitura v1 e staging privado com permissões canônicas (não finais). CI estende pipeline real descartável da captura até staging, incluindo diretório vazio. Nenhuma alteração em site vivo, nenhum backup real, chave ou restauração final. Quiescência real, memória/disco, descarte de staging e worker separado ainda pendentes.


## Ensaio completo do envelope e staging de backup por descritores - build 000231

230 SHA f81feb7178a4ec6b81ab0d84d54bc106bede3b6b, quatro PR e três push CI aprovados, ativa 30/12 04h31 BRT (login Build 230, healthz e teste HTTPS 200). Fase04 push 52701644603/job 163102233625 comprovou em namespace descartável marcador root associado a boot, namespace e handles reais, alteração de elemento sem mudança de identidade e recriação sem adoção; três testes de restauração candidata não-root com SQLite aprovados. 231 integra CLI não-root para envelope de backup, comandos fixos, chave lida apenas de descritor 3, contexto exato, stdin/stdout privados, sem caminhos/segredos em argumentos. CI passa ZIP Python por pipe PHP/libsodium, verifica sem plaintext, decodifica para memfd de fixture limitado e selado, restaura candidato por UID e consulta SQLite; truncamento recusado. Nenhum backup ou restore live, chave produtiva, adaptador root ou captura de site vivo. Memória e quiescência reais devem ser admitidas e provadas antes do worker; CI pendente.


## Preparo privado de restauração e prova de identidade do firewall - build 000230

229 SHA 576302dfdc2fe7d5284be6fa6f63c138d633a1c1, quatro PR/três push CI aprovados, ativa em 30/12 às 04h19 BRT (login Build 229, healthz e teste HTTPS 200). Fase04 push52699946199/job163096634623 comprovou nftables real em namespace descartável: criação exclusiva, checagem de sintaxe sem mutação, elementos IPv4/IPv6, reversão, tabela concorrente recusada, sentinela preservada; escritor UID não-root 4 testes aprovados. Fase02 push52699946159/job163096634637 comprovou envelope secretstream completo, chave/contexto errados, truncamento, adulteração e lixo final recusados. Nenhum firewall/site backup real alterado. 230 acrescenta prova de propriedade firewall vinculada ao boot, namespace, handles dos objetos e lista exata, marcador root privado e criação só após transição positivamente comprovada; teste em namespace descartável inclui recriação e mudança de elemento. Ainda sem adaptador root instalado para mutação, persistência ou recuperação de marcador. Restauração candidata de arquivo previamente autenticado e verificado, UID do site, diretório privado vazio, descida sem links, exclusividade, tamanho/hash e SQLite quick_check, guardas antes/depois; nenhum destino live, publicação, diretórios vazios ou permissões finais. 428 testes de sites (13 skips) e 19 release (1 skip) locais passaram; CI pendente.


## Correção da criação exclusiva de tabela e envelope autenticado - build 000229

228 SHA 24ec6d40a172aa57ecf93e2b6f500e85bc5acc65 rejeitada em Fase04 PR e push (push 52699534786/job 163095304088). Teste real de firewall em namespace isolado recusou a estrutura após lote de criação; nenhuma instalação 228 autorizada. Escritor de backup não-root e ensaios Debian de bancos/sites passaram nesse run. 229 substitui sintaxe composta por lote atômico de comandos explícitos: create exclusivo de tabela, dois conjuntos tipados, uma cadeia, duas regras de 80/443 e um elemento; mantém prova estrita e registra JSON sintético por transição para verificar a causa. Acrescenta envelope independente de backup de site em PHP CLI/libsodium secretstream, frames canônicos de 64KiB, limite 264MiB, AD vinculada à identidade, final obrigatório, verificador sem saída plaintext; teste CI com chave/contexto errados, truncamento, adulteração e lixo final. Ainda sem produtor real, armazenamento de chave, restauração ou executor firewall; PHP não disponível no ambiente local, CI obrigatório. Nenhuma regra/pacote real alterado.


## Transação estreita de firewall e produtor de arquivo de backup - build 000228

227 SHA cd07d354fc45ca308f233fa5abca69b2812c61bd, CI quatro PR/quatro push aprovado, ativa 30/12 04h01 BRT (login Build 227, healthz e teste HTTPS 200). 228 prepara lotes nftables fixos de criação exclusiva, adição/retirada individual e reversão condicionada à prova exata, com contrato de journal, aprovação, snapshot e console. CI ensaia somente namespace descartável e tabela alheia sentinela. Nenhum adaptador root/rota nem regra real alterada. Escritor ZIP limitado sob UID não privilegiado a partir de snapshot privado já comprovado; descritores sem links, metadados estáveis, hashes/limites e cópias SQLite comprovadas por origem. CI não-root testa com SQLite real; ainda não é produtor de snapshot real, criptografia, cópia persistente ou restauração (diretórios vazios não representados). 422 testes sites (13 skips), 16 componentes, 34 protocolo/conexão e 19 release (1 skip) passaram localmente. CI pendente. Próximas etapas: produtor de snapshot privado e criptografia autenticada, adaptadores autorizados e prova de firewall/host MariaDB sem ativar na VPS Lite.


## Preparo MariaDB restrito ao APT original e manifesto de backup de site - build 000227

226 SHA 787eddfeaf503849e3c5a5cf8e23c97616512aa3, quatro PR/três push CI aprovados, ativa 30/12 03h45 BRT (login Build 226, healthz e site teste HTTPS 200). CI Debian real push 52695122147/job 163080981586 confirmou 202 arquivos mysql:mysql 0660, três diretórios 0700 e um arquivo root:root 0644; recibo de fixture e versões reais aprovados, máscaras sintéticas explícitas. Mesmo run/job 163080981696 nftables isolado confirmou JSON e recusa de regra extra/tabela alheia preservada. 227 liga a emissão do recibo ao preparo APT genuinamente novo, versões exatas e máscaras comprovadas, worker recusa banco externo/parcial antes de criar marcador global e nunca emite recibo retroativo. Instalador CLI usa versões exatas e política temporária de não iniciar daemons; emite recibo somente após preparo novo. Nenhum pacote/serviço novo ativado na VPS. Prepara manifesto ZIP de backup de site (identidade exata; conteúdo público/app/dados; caminho, tipo, tamanho e SHA-256; limites de diretório central, sem links, duplicatas, extração ou entradas não previstas). SQLite exige cópias pela API; este verificador não comprova consistência SQLite, criptografia, criação de backup nem restauração real. 414 testes de sites (13 skips), 16 componentes, 5 preparo, 34 protocolo/conexão e 19 release (1 skip) aprovados localmente, CI pendente.


## Diagnóstico de metadados MariaDB e prova de firewall em namespace - build 000226

225 SHA f31937fd132e307bea2daa9918c0886a0501eddb CI Fase04 PR e push falhou no ensaio de metadados do datadir recém-inicializado (push 52692675178/job 163072926802, categoria metadados inseguros, causa específica ainda não comprovada). Não instalada; QA permaneceu 224 às 03h27 (login/healthz e teste HTTPS 200). 226 mantém a recusa de permissões inseguras, permite arquivo regular com escrita no grupo apenas se proprietário e grupo são mysql exclusivos, provando membros e GIDs primários. Diretórios, arquivos root/grupos externos, outros e modos especiais continuam recusados. Fixture descartável registra só categorias de modo/UID/GID para localizar eventual outra divergência. Inclui inventário nftables somente leitura: tabela própria inet, dois conjuntos de endereços individuais, cadeia policy accept e apenas duas regras HTTP/HTTPS, sem SSH/painel; recusa objetos inesperados, JSON duplicado/ambíguo ou escopo mais amplo. CI real em namespace de rede isolado e descartável, com sentinela de tabela alheia, prova formato JSON e recusa regra sintética extra; nenhuma alteração de firewall do servidor. 409 testes sites (13 skips), 12 componentes, 34 protocolo/conexão e 19 release (1 skip) passaram. CI pendente; jamais liberar 225 rejeitada.


## Comprovante privado de preparo MariaDB novo - build 000225

224 SHA 4122909c27539e1031047ca291fc817de18ed14e, quatro PR/três push CI aprovados, atualização real autenticada concluída em 30/12 03h11 BRT; intervalo automático ativo, próxima busca 03h26. 225 prepara prova de instalação comprovadamente nova: recibo exclusivo ligado a pacote/versão, máscara inativa e metadados privados de árvore inicializada, sem ler dados; caminhada limitada por descritores de diretório sem seguir links, recusando arquivos inseguros, mudanças simultâneas e divergências. Consultas fixas dpkg/systemctl, recibo ausente nunca é criado pelo verifier. Ensaio Debian descartável confere versão real dos pacotes e árvore recém-inicializada de fixture, usa máscaras sintéticas explícitas (não há systemd no container). Nenhuma emissão de recibo da VPS, instalação de pacote, ativação ou adoção de banco existente. 405 testes sites (13 skips), 12 componentes, 34 protocolo/conexão, 19 release (1 skip); CI pendente.


## Reservas de bancos opcionais independentes no preflight - build 000224

223 SHA 63c80ac1455bdc0de9e5a7223c61595f4a659cd2, quatro PR/três push CI aprovados, atualização real concluída às 02h56 de 30/12 BRT, painel autenticado confirma build 223 e instalação verificada, timer ativo (próxima busca 03h10), login, healthz e site de teste HTTPS 200. 224 separa prova de ledger Redis do estoque de serviços, exige prova completa de MariaDB quando limite gerenciado existir e mantém prova Redis-only/Lite quando ausente; alteração concorrente do limite recusa. PHP/Python recebem soma comprovada; Redis usa parcelas independentes e confirma transição exata sem deduzir MariaDB por módulo. A homologação de fixture Redis ainda exige inventário sem opcionais ativos. Nenhuma ativação MariaDB, Redis, alteração SQL ou de serviço real. 401 testes de sites (13 skips), 12 componentes, 34 protocolo/conexão e 19 release (1 skip), CI pendente.


## Limite MariaDB e proteção de retirada do site - build 000223

222 SHA 7038caf4afe3b6a547efdd7bc7a2ba41e1c8cbc3, quatro PR e quatro push CI aprovados, ativa 30/12 02h41 BRT. Diagnóstico real autenticado da build 222 confirma timer ativo/habilitado e sete cópias diárias reconhecidas, última de 30/12 02h40 (0,10 MiB), mas entrada desconhecida mantém revisão: não comprova integridade do inventário, restauração nesta VPS nem correlação com execução de serviço bem-sucedida. Nenhuma entrada alterada, diagnóstico administrativo de metadados pendente. 223 acrescenta contrato de inventário misto com prova separada das reservas, leitura fixa de identidade systemd e guarda de remoção antes de qualquer mutação de site quando existe limite MariaDB gerenciado (inclusive quando parcial/inconclusivo). Não ativa MariaDB, não executa SQL de escrita, não descarta banco e não muda configuração de serviço. Testes locais 399 de sites (13 skips), 12 componentes, 34 protocolo/conexão e 19 release (1 skip). CI Debian completo pendente.


## Evidência parcial de backup e orçamento opcional separado - build 000222

221 SHA c708a96ec71d5b57d74865f3e31e077a8976e0ed, quatro PR/três push CI success incluindo Fase02, ativa 30/12 02h25 BRT login/healthz e site teste HTTPS 200. Painel autenticado confirmou recomendações Lite (963 MiB, 606 disponíveis; um domínio, SQLite, MariaDB incompatível) e timer ativo/habilitado; leitura 02h26 identificou entrada não reconhecida no inventário de backup. 222 preserva exigência de revisão de todo o inventário mas comprova separadamente apenas metadados de cópias diárias reconhecidas e eventual correlação com serviço bem-sucedido; nunca segue, lê, remove, divulga ou aceita a entrada desconhecida. Acrescenta contrato puro de reservas Redis e MariaDB separadamente verificadas; sem ativação real.

## Concorrência de SQLite e preparação de transação MariaDB - build 000221

220 SHA 5fd362f9024e14fc48ce7809718df5e63165c703: quatro PR aprovados, push Fase02 falhou no run 52682234301/job 163038840625 (limite concorrente recebeu 503, fixture do painel sem SiteDataJobs.php e HTML truncado); não instalada, QA continua 219 às 02h10 BRT. 221 corrige fixture completa, exige footer e fim do HTML, e trata a janela transitória de desaparecimento do journal SQLite com uma leitura lstat sem seguir links; arquivos presentes continuam exigindo tipo, proprietário, link único e modo privado. Categorias fixas de erro sem dados sensíveis; limites e expectativas concorrentes inalterados. Acrescenta transação pura MariaDB com aprovação, orçamento, journal, prova e rollback sem remover dados, sem adaptador real ou serviço ativado. 220 permanece rejeitada; validar todo CI de 221 antes da atualização.

## Perfil Lite e motivo do inventário de backups - build 000220

219 SHA 32da45c1ca8abce26d5df043bed996b866734641, CI quatro PR/quatro push aprovado, ativa 30/12 01h50 BRT (login, healthz e teste HTTPS 200). Diagnóstico autenticado 01h51 confirma timer diário ativo/habilitado, inventário privado não comprovado; cópias ainda não verificadas. 220 distingue diretório, entradas intermediárias/desconhecidas, metadados, datas e retenção em mensagens fixas sem divulgar nomes nem ler arquivos; recusa inalterada. Acrescenta recomendações compartilhadas CLI/painel para perfil leve, um domínio principal e subdomínios isolados sujeitos a capacidade real; bloqueia MariaDB abaixo de 1800 MiB no plano e catálogo conforme preflight root. Não altera recursos reais.

## Diagnóstico de backup por etapa e prova MariaDB local - build 000219

218 SHA 7fd8df7292443796bf1f5b48cf3c8296895c9131, CI quatro PR/quatro push aprovado, ativa 30/12 01h30 BRT (login, healthz e teste HTTPS 200). Diagnóstico autenticado de backup 01h31 retornou inconclusivo sem alteração. 219 distingue falha na consulta de serviço, timer e inventário privado com categorias fixas, sem divulgar dados/arquivos nem alegar cópia verificada. Acrescenta adaptador root somente leitura para prova MariaDB de unidade, socket, configuração e inventário completo; ensaio CI verifica propriedade e modo real do socket descartável. Nenhuma instalação, ativação, SQL de escrita, restauração ou alteração de firewall na VPS.

## Diagnóstico de backup e plano estreito de firewall - build 000218

217 SHA 510875df12f8e7fbdde9c4c901c8a53d2d962be7, quatro PR e tres push CI success, ativa 30/12 01h09, login HTTPS, healthz e teste HTTPS 200. Ensaio push Debian 13 Fase04 run52674915504 job163014789460 provou contrato real MariaDB: skip-networking/socket, plugin unix_socket, baseline exata quatro schemas/tres contas locais, dois tenants com SHOW CREATE/GRANTS, privilegios literais e recusa de privilegio global ampliado, inventario compartilhado. PHP/PDO e isolamento cruzado continuam aprovados. Nenhum MariaDB ativado na VPS Lite.

218 integra diagnostico somente leitura dos backups criptografados do painel: status do servico/timer, contagem e metadata de arquivos privados, correlacao da ultima execucao bem-sucedida com copia correspondente. Nunca le chave, ciphertext ou banco no diagnostico; servico diario existente confere restauracao separada. Nenhuma restauracao ou copia real acionada. Prepara plano puro firewall apenas bloqueio IPv4/IPv6 individual HTTP/HTTPS 80/443, tabela propria policy accept, sem SSH/painel/flush global, origem protegida e digest. Sem executor ou alteracao de regras.

## Contrato e inventário MariaDB comprováveis - build 000217

216 SHA 5e33c5d41fba838f88af3bd79be3931bbfeef38a, quatro PR e quatro push CI success, ativa 30/12 00h55 login HTTPS, healthz e teste HTTPS 200. Redis segue nao ativado.

217 une contrato SQL de MariaDB local e inventario puro: configuracao socket/limite 350MiB, plugin unix_socket e contas exclusivamente locais, prova literal de schema/identidade/grants e privilegios, baseline de sistema, ledger por site/UID e reserva compartilhada uma vez. Guarda de exclusao exige retirada explicita com backup de banco persistente. CI descartavel estende ensaio real para SHOW CREATE/GRANTS/privilegios, rejeita GRANT PROCESS sintetico e restaura, compara inventario completo fresco/tenants. Nenhuma rota, servico ou SQL na VPS; host Lite 963MiB nao admite MariaDB. Proxima: revisar prova Debian e adaptadores; backups e firewall em preparacao.

## Cache Redis opcional por site - build 000216

215 SHA 4ab3cf101ae9044cf46492fbbb02a2a650256f57, quatro PR e quatro push CI success, ativa 30/12 00h38, login HTTPS, healthz e teste HTTPS 200. Nenhum cache executado.

216 integra plano e confirmacao por site publico ativo no painel de bancos: acao fixa ativar/desativar, fingerprint do inventario e digest exato, HMAC/TOTP/snapshot, gate real e capacidade, fila exclusiva; sem comandos livres ou TCP. Desativar exige confirmacao de perda do conteudo volatil, nunca arquivos/banco do site. Status e socket exibidos somente apos prova exata. Redis permanece opcional e depende de pacote e ensaio real; SQLite padrao. MariaDB: contrato de host e tenant em preparacao, sem ativacao em 1GB.

## Homologação local Redis pelo painel - build 000215

214 SHA 0d2ac7ae6ad3315d8a35c64409200219e6b0f8e5, quatro PR e tres push CI success, ativa em 30/12 00h24 login HTTPS, healthz e teste HTTPS 200. Busca anterior 00h09 ainda nao encontrara versao aprovada; proxima busca 00h23 instalou sem intervencao.

215 integra verificacao Redis somente leitura e ensaio local mediante TOTP/snapshot reais, fila exclusiva, gate de capacidade e componentes, estado fixo e polling HMAC. Falhas depois de iniciar diario exigem revisao, nao repeticao. Nenhum cache real ativado; pacote ausente na VPS, mantenedor precisa primeiro liberar revisao e optar por preparar Redis se capacidade permitir. Proxima: plano e confirmacao por site, com descarte explicito de cache volatil ao desativar; SQLite padrao.

## Homologação Redis por dois UIDs e fuso verificado - build 000214

213 SHA 24d1e5c59973f40e073574a3c917b7ca48588dc2, quatro PR e tres push CI success, ativa em 29/12 23h56, login HTTPS, healthz e teste HTTPS 200. Na 212, diagnostico real autenticado confirmou fuso America/Sao_Paulo ja correto, nenhuma alteracao necessaria. RAM total 963MiB, componentes PAM/Python/Redis/MariaDB ausentes e revisao de componentes pendente; nenhum runtime opcional ativado.

214 prepara ensaio root Redis com duas contas ficticias sequenciais, sockets Unix de UID, unidade 64MiB exata, comandos de cache permitidos e administrativos negados, recusas cruzadas reais, retirada e prova de painel/orcamento/inventario preservados. Gate root 0600 com relatorio exato, fixtures retiradas, pacotes e stock mascarado. Estado de Redis ainda nao usado muda para subdiretorio ja permitido pelo sandbox do worker. Ativar cache exige gate; desativar preserva prova independente. Nenhuma rota ou execucao real nesta entrega. Proxima: integrar confirmacoes e status sem iniciar servicos; 1GB mantem SQLite, MariaDB exige perfil maior.

## Ciclo Redis por site e orçamento misto - build 000213

212 SHA 8760d6932b64e0f8b2c20cdf004392df93901ad3, quatro PR e quatro push CI success, ativa confirmada em 29/12 23h40 por login, healthz e teste HTTPS 200. A interface de fuso espera verificacao e confirmacao pessoal; nenhuma mudanca real feita.

213 prepara ciclo Redis root sem rota: cache volatil por UID, socket privado, config nao secreta em diretorio separado /etc/vps-control-redis, unidade limitada e global mascarada, prova PING/SET/GET/DEL e recusa administrativa. Diario privado e rollback dos recursos exatos; desativacao explicita sem apagar dados de sites, estado incerto exige revisao. Adaptador de plano/confirmacao revalida capacidade, pressao, inventario/locks, release compativel e orcamento apos operacao. Admissoes PHP/Python e ensaio passam a somar reservas opcionais comprovadas; legado sem artefatos gerenciados conserva orcamento, divergencia bloqueia. Remocao verifica cache antes de alterar recursos. Nenhuma ativacao na VPS; falta ensaio systemd QA e interface, MariaDB separado.

## Configuração do fuso pelo painel e inventário Redis - build 000212

211 SHA 87157d2f0fbed9cad8ae533f58f674c529801fbc, quatro PR e tres push CI success, ativa 29/12 23h25, login HTTPS, healthz e teste HTTPS 200. Nenhum fuso alterado.

212 integra plano somente leitura e confirmacao de fuso America/Sao_Paulo na aba administrativa, via fila exclusiva e worker root, HMAC, CSRF, snapshot e TOTP; falha anterior bloqueia aplicacao, nao diagnostico; polling e mensagens fixas. Root preserva servicos, timers e relogio real. Sem operacao real ate confirmacao pessoal. Tambem prepara inventario Redis somente leitura com identidade UID/GID e site estavel, limites e unidades exatas, socket/diretorio, recusa de orfaos, stock global e listeners TCP. Nenhuma chamada nas admissoes ou ativacao de cache ainda. Proximo: ciclo Redis, orcamento e guardas de remocao; restante de bancos, backups, seguranca e instalador.

## Fuso do servidor com prova e manutenção controlada - build 000211

210 SHA eeb79270ef277aa09c9d0bbe827b06fc14d3be2a, quatro PR e tres push CI success, ativa confirmada 29/12 23h11 login HTTPS, healthz 200 apos uma tentativa com timeout e teste HTTPS 200. CI Debian 13 real run push 52658578154: job 162960927987 comprovou MariaDB PHP/PDO em dois UIDs, recusa cruzada e sem TCP; Redis dois sockets, cache separado, comandos administrativos recusados e sem TCP. Job 162960928511 comprovou WSGI e ASGI de codigo enviado, UID real, probe e rollback. Nenhum runtime opcional foi ativado na VPS.

211 prepara inspecao de fuso por tzdb root, localtime e texto legado, plano exato para America/Sao_Paulo e adaptador root sem rota. Exige par compativel futuro, locks, janela QA, fila exclusiva, revisao anterior ausente, snapshot e aprovacao vinculada ao estado. Chamada fixa timedatectl set-timezone, nunca set-time/NTP/RTC; confirma symlink antes de reconciliar arquivo legado exato, preserva epoch, servicos/listeners e timers, journal privado e revisao se inconclusivo. Nao altera fuso nesta build. Proxima: integrar controles administrativos e inventario de reservas opcionais sem alargar acesso.

## Bases opcionais MariaDB/Redis e ensaios de aplicações - build 000210

209 SHA 88fba48525772695103233acccf2a86b6bcfcf58, quatro PR e quatro push CI success, 29/12 22h59 ativa por login HTTPS, healthz e teste HTTPS 200. A publicacao inline fica condicionada a homologacao de Python e site publico ativo.

210 adiciona plano puro de isolamento MariaDB por socket/UID/banco, sem TCP, privilegios explicitos e limite de conexoes; Redis privado por site com socket 0700, cache 32MiB sem persistencia, servico 64MiB e comandos restritos. Planejamento soma tetos configurados e reserva; recusa MariaDB abaixo de 1800MiB. Sem instalacao, ativacao, endpoint ou SQL na VPS. Novos ensaios CI Debian 13 descartavel com MariaDB/Redis reais e PHP PDO, dois UIDs, recusa de acesso cruzado/administracao e TCP; estende smoke Python para staging, troca, resposta real e rollback sob UID. CI obrigatorio. Fuso e demais modulos ainda em desenvolvimento.

## Publicacao inline Python pelo painel - build 000209

208 SHA ad40c78e26220d53faa76fde339589d1075a7643, quatro PR e tres push CI success, 29/12 22h41 confirmada ativa por login HTTPS e healthz/teste HTTPS 200.

209 integra formulario administrativo de codigo UTF-8 ate 2 KiB com TOTP e confirmacao de snapshot. Valida site WSGI/ASGI publico ativo, fingerprint e metadata HTTPS, gate real, SHA do codigo, fila e worker root protegido, sem ampliar limites de corpo/socket existentes. Codigo trafega apenas em fila privada e staging sob UID, nao em resultados/logs. Status vinculado ao pedido por HMAC e polling, falha com rollback exato e verificado de codigo ou revisao sem replay. Nenhum deploy real nem instalacao de pacote executado; gate permanece bloqueado ate homologacao pelo mantenedor. ZIP maior/dependencias futuras; MariaDB/Redis em planejamento isolado.

## Adaptador privado de deploy Python - build 000208

207 SHA 55da5101937c548561fcede0611a6a5fb84d10f8: quatro PR e tres push CI success, 29/12 22h25 confirmada ativa por HTTPS login, healthz 200 e teste HTTPS 200.

208 prepara adaptador root QA para codigo inline UTF-8 de ate 2 KiB, hash e snapshot/TOTP obrigatorios no futuro chamador, par de releases compativel, gate Python, locks e fila exclusiva, prova de inventario/HTTP/TLS/certificado/alias. Staging e troca sob UID dedicado, suspende apenas socket e servico proprios, verifica codigo e HTTP 200/nonce HTTPS, rollback de codigo exato (nao restaura data). Historico privado limitado e recusa de transacao incerta. Sem rota ou execucao de deploy na VPS nesta build; futura 209 integra agente e painel. Pacotes e homologacao ainda aguardam mantenedor.

## Troca de codigo Python privada com rollback comprovado - build 000207

206 SHA d2c69de4bd22c2c3a92e31b491838714d048fa73 CI quatro PR e tres push success; ativa confirmada 22h08 por login HTTPS, healthz 200 e site teste 200. Nenhuma instalacao de pacote ou ativacao de aplicacao, fila administrativa aguarda mantenedor amanha.

207 adiciona coordenador com manifestos exatos anteriores/candidatos, digest de aprovacao, journal previo e recusa de replay. CLI fixa stage/snapshot/switch/restore exclusivamente sob UID do site, sem shell; troca main.py e uploaded_app com renameat2 sem sobrescrever e backup privado; restaura somente arranjos parciais comprovados, preserva venv/data/public e bloqueia divergencias. Testes de sucesso, falha antes/depois troca, restauracao e segunda versao com wrapper identico; 332 sites (13 skip), 12 component, 29 protocolo/conexao, 19 release (1 skip) locais passaram. Nao habilita deploy nem inicia/paralisa runtime nesta build, adaptador root e endpoint ainda pendentes. Proxima etapa: adaptador exato sob locks, gate real Python, HTTPS/aliases e health, pequeno deploy inline autorizado para primeira prova sem elevar limites globais, upload maior separado.

## Ingresso privado e staging Python sem ativacao - build 000206

205 SHA 15d95b6a4279c55cc97f2c98c83b96b3b18b162a, CI quatro PR e duas push success, 205 ativa confirmada 21h54 por login/healthz/teste HTTPS 200 e painel autenticado. Componentes mostra somente dois passos da revisao, instalacao e homologacao bloqueadas, pacotes ausentes. Diagnostico somente leitura novo concluido 21h55: historico e estado atual comprovam falha antes de alterar recursos; liberacao depende de confirmacao pessoal real do mantenedor. Aba Atualizacoes confirma agenda a cada 15 min, escolha diaria com horario Brasilia e TOTP; nao alterada. Mantenedor avisado; testes pessoais amanha. 204 nunca instalada por CI reprovada.

206 inclui parser ZIP Python restrito (4 MiB compactado, 8 MiB descompactado, 100 entradas, caminhos/tipos/hash deterministico, sem dependencias pip, links, traversal ou arquivo de ambiente), ingresso privado fixo com ID/hash/TTL, O_NOFOLLOW e verificacao estrita UID/GID/mode/inode antes/depois; staging somente sob UID dedicado em app/.deploy-ID com wrapper de probe do inventario e pacote uploaded_app. Nao altera main:app ativo, venv, data, DNS, TLS, unidades ou sites; nao executa codigo enviado. Sem formulario, worker deploy ou diretorio de ingresso provisionado ainda. Testes sinteticos POSIX (inclusive drop UID em CI root) verificam candidato, recusa e preservacao de codigo/venv. Proximo: provisao privada e fluxo de upload/deploy confirmado/rollback sob locks, mantendo gate real. Ver docs/decisions/PYTHON_BUNDLE_DRAFT.md.

## Regressao de renderizacao segura na CI - build 000205

204 SHA c2cfc130d3624df30ff80398f8a9cd256d3a081e reprovada no CI Debian Fase04 antes de qualquer publicacao na VPS. Teste de inventario PHP exigia os formularios de preparacao e ensaio mesmo sem agente, comportamento propositalmente bloqueado em 204. Corrigida fixture: comprova que a tela sem agente mantém diagnostico/polling e omite controles mutaveis; regra compartilhada de controles testada com estado ausente, revisao, fila ocupada, pacotes ausentes e preparados. Nao relaxa seguranca. 205 substitui 204 rejeitada; par de agenda continua >=203, codigo da correcao e agenda preservados. 203 segue estabilizada; aguardar CI e instalacao 205. Draft upload Python passa a ser 206, ainda sem habilitar upload/deploy.

## Agenda diaria configuravel e fluxo de revisao sem confusao - build 000204

203 SHA a1ba275a1ff764f2348d83ecd151d0112e57a472, CI quatro PR/quatro push success; 203 ativa confirmada 21h37 login HTTPS, healthz 200 e teste HTTPS 200. Mantenedor relatou 21h37 que nao conseguiu liberar fila e prefere validar amanha. Tela 202 autenticada mostrou marcador ainda presente e tentativas de homologacao SFTP 21h36 e Python 21h37 recusadas por revisao anterior, pacotes ausentes. Motivo da eventual confirmacao de liberacao nao foi comprovado; fluxo permitia enviar homologacoes antes da liberacao e exigia janela de 180s mesmo para remover apenas marcador. Corrigido: agente recusa pedidos comuns enquanto marcador existir, painel mostra passos da revisao e oculta preparacao/ensaios bloqueados e ensaio sem pacote; TOTP invalido volta ao painel com mensagem clara. Worker registra resultado/causa fixa da tentativa de liberacao, preserva historico e impede repeticao sem novo plano. Para liberacao apenas do marcador comprovado, sob locks e fila exclusiva, mantem root, opt-in QA, updater nao rodando e prova exata, sem margem de 180s (continua obrigatoria para APT/ensaios). Nenhum recurso foi liberado por assistente; aguarda reteste pessoal.

Agenda 204 permite escolher diaria HH:MM em America/Sao_Paulo ou intervalo 15 min via painel com TOTP. Exige par ativo/rollback ambos >=203, locks de painel e fila, revisao de atualizador; escrita protegida do sidecar e estado com desativacao anterior e reativacao somente se ja habilitada, falha nao instala. Conserva intervalo atual ate escolha explicita. Testes locais: 22 Github QA (4 skip), 4 config, 311 sites (13 skip), 12 component, 29 protocolo/conexao, 19 release (1 skip); CI PHP/Debian necessario. Proximo: confirmar 204 instalada e manter lista de homologacao para amanha; desenvolver deploy Python privado, SFTP/backup/servicos e instalador.

## Base de agenda diaria protegida e diagnostico real de revisao - build 000203

202 SHA 68dfb0177aaf2aa2bee60545b13fca18863ce7a7, quatro PR e quatro push CI success, ativa confirmada 21h23 por login HTTPS, healthz 200, site teste HTTPS 200 e painel autenticado. Diagnostico real executado 21h24 em Componentes: historico e estado atual comprovam falha anterior a alteracao dos recursos, fila pode ser liberada sem instalar/remover pacotes. PAM e Python seguem ausentes. Mantenedor avisado; aguardar confirmacao pessoal de snapshot/TOTP, sem repetir instalacao. Exclusao de teste ainda pendente.

203 prepara leitura estrita de agenda opcional em sidecar root:agent 0640, sem mudar schema de auto.json. Intervalo QA atual 15 min preservado; modo diario HH:MM em America/Sao_Paulo calcula proxima janela civil, janela de uma hora, nao instala se a janela foi perdida ou next_check diverge do horario, pausa em sidecar invalido. Exibe modo/horario e resultado da janela no painel. Nao grava sidecar ou muda agenda nesta build: proxima build com duas releases compativeis habilitara configuracao confirmada/TOTP. Validacao local automatizada; CI Debian/PHP e instalacao real ainda pendentes.

## Diagnostico de revisao administrativa e liberacao comprovada - build 000202

201 SHA 27af9ca53dc44290e128699619b42ff9682c6d82, quatro PR e quatro push CI success; 201 ativa confirmada 21h07/08 login e healthz HTTPS 200, teste HTTPS 200. Mantenedor relatou 21h04 Revisao administrativa necessaria. Painel autenticado 21h08 confirmou PAM pacote ausente, Python pacote ausente, nenhum gate homologado, marcador global de manutencao anterior exige revisao; pedido na fila ha 5s observado (nao repetir). Causa especifica ainda nao comprovada, possivel falha antiga antes do APT.

202 adiciona diagnostico root somente leitura do marcador/job/result/logdir e historicos APT/Python/SFTP, pacote instalado e dpkg audit, politica de inicializacao, PAM/ingress exatos, acesso SFTP vazio, servicos/SSH/orcamento hosting. Somente se log privado vazio e todos os limites independentes comprovados gera plano de liberacao vinculado a job/inode/hash/estado/pair. TOTP/snapshot explicitos para remover exclusivamente marcador global, revalida digest sob locks e preserva todos os diarios/resultados anteriores e registra recuperacao privada. Nunca instala/remove pacote, altera arquivos de site, ativa daemon ou limpa transacao/fixture incerta. Codigo fixo review-plan/apply, status visivel. Caso historia inconclusiva (APT/fixture/politica/logdir) informa motivo e bloqueia liberacao. 306 sites (13 skip), 11 component-worker, 27 protocolo/conexao, 19 release (1 skip) locais passaram; CI obrigatorio. Aguardar 202 ativa antes de diagnosticar de fato, nunca afirmar resolucao antecipada.

## Status persistente e diagnostico da manutencao - build 000201

200 SHA 7e5361b4086da440ff9e36e28adbcea7fa7a30b1, quatro PR e quatro push CI success, 200 ativa confirmada 20h54 login HTTPS build e healthz 200, teste HTTPS 200. Mantenedor informou 20h48 completar formulario PAM e 20h50 que nao deu certo/ficou pedido, sem estado exato confirmado; solicitada etapa/status. Nao repetir mutacao ou declarar pacote instalado sem prova. 200 posiciona resultado imediatamente abaixo do plano e mostra status automatico; usuario avisado da versao instalada.

201 mostra estado real dos pacotes python e libpam-pwdfile via dpkg-query, metadados dos gates root, idade da fila de componentes e bloqueio anterior. Worker publica ultima operacao/status por componente em metadata root 0644 com acao/job/instante e codigo fixo da causa (sem excecao bruta, credenciais, tokens ou resposta APT). Interface persiste resultado entre navegacoes e permite reabrir plano/acompanhamento com HMAC da sessao; nao reenvia pedido, nao libera gate por metadata nem limpa marcador review automaticamente. Root distingue falta de pacote, fila/janela atualizacao, plano mudado, revisao, capacidade, schema, SSH/servicos e etapa do ensaio. 302 sites (13 skip), 10 component-worker, 27 protocolo/conexao, 19 release (1 skip) locais passaram. CI obrigatorio. 201 nao executa pacote/ensaio, sem porta SFTP externa. Proxima etapa, conferir estado real e diagnosticar causa na VPS assim que 201 ativa; continuar deploy Python, SFTP externo seguro, bancos, agenda, backups, seguranca, instalador e identidade.

## Homologacao Python real e habilitacao protegida do cadastro - build 000200

199 SHA 67fe522011af650371df8b0ce18d3168fb14ec21, quatro PR e quatro push CI success. 199 ativa 20h44–45 comprovada pelo painel autenticado e healthz/login HTTPS 200; teste HTTPS 200. Usuario entrou na sessao cloud, aba Python mostra Inventario preparado (schema6 confirmado visualmente), sites PHP presentes. Componentes mostra Python pacote ausente; plano PAM na VPS passou em 20h44, libpam-pwdfile 2.0-1+b1 unico pacote, pair 199/198; deixado formulario aberto para snapshot/TOTP do usuario, nao instalado pelo assistente. Sites: cdns.dev.br zona autorizada aparece como base prefixo; caetano publicado SSL segundo metadata, HTTP externo 403 (nao declarar funcionalidade completa); uilian falha HTTP anterior; teste permanece revisao 20h23 e opcao de retomada ja visivel com etapa generica de operacao interrompida (job legado sem diagnostico). Aguardando tentativa explicita usuario, nao excluir automaticamente.

200: prova local real WSGI/ASGI via systemd QA com duas contas sinteticas sob locks exclusivos, uma aplicacao ativa por vez, memoria verificada antes, data privada gravavel sob UID, nega leitura conta cruzada, escrita app, socket conta cruzada, AF_INET, prova HTTP 200 e UID; retira apenas unidades/ambientes exatos, backups/quarentena e preserva fingerprint inventario/painel/listeners. Relatorio root privado com flags completas, fixtures aposentadas e ausencia recursos; gate SHA/pair >=199, schema6, pacote e agente exato; metadata root:agent 0640 sem informacao privada. Protocolo fixed python-smoke com TOTP/snapshot no worker ja root; habilita escolha PHP (padrao) ou WSGI/ASGI no cadastro completo/prefixo so apos leitura metadata e schema6; root runner/ativacao revalidam gate antes de criar conta/runtime, nenhum DNS/app real executado. UI explicita starter de teste, deploy de codigo proprio ainda pendente. Status de manutencao foi movido imediatamente abaixo do plano com ancora no resultado para corrigir dificuldade no tablet. 302 sites (13 skip), 9 component-worker, 26 protocolo/conexao, 19 release (1 skip) locais passaram; CI PHP/real Debian obrigatorios. Nao executar smoke ou instalar pacotes automaticamente.

## Homologacao SFTP pelo painel, subdominio por prefixo e recuperacao segura - build 000199

198 SHA 95129154ca75c68f9228fe7d0c73d54fa4ef43ef, quatro PR e tres push CI success. CI Debian 13.8 real push 52634339301 job 162880254153 confirmou plano exato APT Python 14 pacotes (libuv1t64), PAM 1 pacote, SFTP senha/chave e WSGI/ASGI sockets UID reais. 198 ativa confirmada 20h25 login HTTPS, healthz 200 e site teste 200; mantenedor avisado. Usuario acessa pelo tablet, informou confirmar migracao Python TOTP sem informar ainda resultado Inventario preparado; nao declarar migracao concluida. Orientado plano read-only PAM na aba Componentes.

20h24 usuario informou exclusao teste.cdns.dev.br permaneceu em revisao; site ainda serve HTTPS 200, outros foram excluidos segundo relato, sem prova independente de estado interno. Causa exata desconhecida sem diario root/console (PC desligado). Implementada proxima build: root diferencia tentativa que falhou antes de diario/backup (provas independentes de todos recursos), checkpoint sem mutacao com rollback HTTP byte exato, e runtime desativado com renovacao intacta (inclui falha moderna de copia antes unlink ou falha anterior a diario). Limites estritos de inventario, UID, SFTP, HTTP/TLS, Cloudflare, quarentena permanecem; historico anterior preservado. Worker captura apenas JSON de diagnostico limitado a etapa fixa, sem dados/provider/tokens, UI mostra etapa e retomada com nome/TOTP. Se houver mutacao incerta continua revisao; nao prometer exclusao real ate reteste. DNS legado manual continua preservado sem propriedade. Sem exclusao executada por assistente.

SFTP: confirmacao TOTP + snapshot dedicada em Componentes, worker root existente toma locks uma unica vez, package proof, PAM/ingress dedicados, fixture QA com duas contas, senha/chave/transferencia/isolamento/troca/revogacao/shell/admin e retirada, so publica gate e metadata se relatorio real completo. Sem acesso externo. Prova de listeners/painel antes/depois, sem reexecutar fixture em review. Cadastro prefixo usa apenas zona Cloudflare autorizada revalidada no POST, preserva endereco completo e admissao RAM real; recomendacao 1GB. Python: prepara data 0700 sob UID do site antes de ReadWritePaths systemd, conserva SQLite existente e recusa symlink/permissoes divergentes; CI fixture ajustada. 296 sites (13 skip), 8 component-worker, 26 protocolo/conexao, 19 release (1 skip) aprovados; PHP/CI obrigatorios. Proximo: draft 200 smoke Python root systemd/gate e cadastro stack, somente apos 199 ativa.

## Correcao de dependencias oficiais Debian - build 000198

197 publicada SHA 45a94dc7469f51d0e53d8006c7b83c042cce46f6. CI Fase04 PR 52633891672 reprovou ANTES de qualquer instalacao na simulacao real por dependencia nova fora do escopo; build 197 nunca aprovada/instalada. Debian 13 documenta python3-uvicorn -> python3-uvloop -> libuv1t64 (https://packages.debian.org/trixie/python3-uvicorn e https://packages.debian.org/trixie/amd64/python3-uvloop). Incluida somente libuv1t64 como biblioteca nova quando python3-uvloop tambem estiver no plano; upgrade de libuv e outros pacotes continuam recusados. Teste negativo e registro exato da simulacao no CI descartavel. 196 ativa e saudavel confirmada 20h08 (login, healthz e site teste HTTPS 200); 198 substitui 197 reprovada, nunca instalar 197. Nenhum pacote foi alterado na VPS; usuario nao precisa agir hoje. Proximo draft independente 199: homologacao real SFTP pelo painel e cadastro subdominio por prefixo, aguardando CI/instalacao da 198.

## Manutencao de pacotes exata pelo painel e aprovacao SFTP - build 000197

196 publicada SHA 4679c774a4570541ddf2308b5f06bdbfac676d5b, quatro PR e quatro push CI success; 196 ativa confirmada em 29/12/2026, 20h08: login HTTPS mostra build, healthz 200 e teste HTTPS 200. 197 liberada para CI. Usuario so testa 30/12, nao pedir TOTP/snapshot/SSH hoje.

Python/PAM: plano APT somente Debian 13 estavel, inventario instalado e simulacao exacta de todos os pins, apenas quatro upgrades Python coordenados mesma revisao e novas dependencias de runtime permitidas; PAM somente libpam-pwdfile. Rejeita origem, pacote/versao, remocao, configuracao extra, multiarch ambiguo, instalacao parcial, drift, capacidade, fila e par release <196. Root executor separa instalacao de codigo, exige snapshot do provedor, plano hash, locks, diario privado e inventario anterior; mascara unidades, policy-rc.d temporaria exata e sem substituir existente, apt nao autentico proibido, revalida pins, dpkg, painel HTTPS local, SSH/servicos/listeners e runtime/import/PAM. Falha preserva diario e snapshot, nao desinstala. Worker de componentes existente aceita apenas plan/apply fixos, plano sanitizado sem digests/estado interno exceto aprovacao, session HMAC, snapshot e TOTP no painel; polling automatico, sem executar nada na VPS. CI Fase04 passa a simular pins e instalar realmente Python/PAM no Debian descartavel antes dos testes existentes (ainda pendente CI197). Root gate SFTP: aprovacao CLI de relatorio real exato agora publica somente metadata vazia root:agent 0640 sob locks, sem hash/credenciais, replay idempotente do mesmo relatorio; exige QA instalada e prova real. Porta externa continua fechada. Falta bootstrap e smoke real na VPS; ligar manutencao de homologacao SFTP ao painel sem alargar sandbox. 287 testes sites locais (13 skip), 7 component-worker, 26 protocolo/conexao, 19 release (1 skip) aprovados; PHP e APT Debian reais via CI.

## Manutencao Python pelo painel e smoke misto QA - build 000196

Python: plano root somente leitura inclui schema5 exato, digest inventario + releases ativa/rollback compativeis. Novo fluxo separado no painel Python (verificar plano, TOTP e confirmacao vinculada ao job/plan digest); fila hosting fixa sem comando livre ou migracao automatica. Root guarda locks e fila quieta, conta painel inicia BEGIN IMMEDIATE e cria backup SQLite consistente, espera handshake; root compara hash/inode/owner, copia em historico privado duravel e prova integridade/schema/digest do backup antes de autorizar ALTER. Child aplica schema6 numa transacao e confirma preservacao de linhas/fingerprints, root verifica e limpa staging exato sem seguir links. Falhas marcam review, nunca restauram banco automaticamente. Testes SQLite reais em fixture, backup/handshake negado, symlink, fila e retorno sanitizado passaram. Ainda nao executada na VPS, usuario so testara 30/12/2026; nao solicitar confirmacao hoje. UI cadastro Python continua bloqueada enquanto dependencias e homologacao pendentes.

SFTP: smoke root explicito QA de duas contas ficticias, guarda locks durante fixture, exige releases >=195, pacote/PAM/ingresso, fila quieta, SFTP vazio, exclui colisao inventario real. Testa senha/chave reais, upload/download, isolamento, troca modo, negacao fallback/shell e revogacao, prova SSH admin inalterado; apos retirada das contas cria relatorio protegido com flags/digest exigidos gate. Falha preserva fixture/diario sem replay. Sem ativacao real (SSH root indisponivel), porta continua loopback; preparar checklist se necessario. 282 testes sites locais (12 skip), 25 protocolo/conexao, 19 release (1 skip) aprovados, PHP fixture CI obrigatorio. 195 publicada SHA 71b2600cb6919ff98d0e36877c29f04f9ef551ea, quatro PR e quatro push CI success, 195 ativa confirmada 19h50 pelo login HTTPS, healthz 200 e site teste 200; 196 liberada para CI.

## Protocolo e interface SFTP senha/chave com gate de QA - build 000195

194 publicada SHA d29cb63fc82de2a0579c43e555923c9e2a96fe77 com 4 PR e 3 push CI success; 193 reprovada nunca instalada. PROVA real no container Debian 13: fase04 job de PR 52625307959, etapa Validar autenticacao SFTP no container descartavel passou, log 19h14: senha/chave, upload/download, isolamento, troca, revogacao, shell negado, SSH administrativo preservado. Teste real VPS/worker/mount/external ainda nao feito; PAM e ingress reais nao preparados. 194 ativa confirmada 19h29 pelo login HTTPS, healthz 200 e site teste 200.

195 adiciona protocolo de grant-password apenas ciphertext OAEP 512 caracteres, status v1/v2 sem hash/digest, PHP senha 16–64 bytes, confirmacao, bcrypt custo12 apos TOTP, envelope slug/fingerprint/purpose, fingerprint revalidado apos TOTP. UI mostra metodo atual e formulario senha somente com gate root, chave/revogacao continuam legadas enquanto gate desligado. Worker revalida gate sob lock, suporta v2 e v1, sem ativacao automatica. Prova de compatibilidade compara arvore de release ativa/rollback e agente ativo, exige ambas builds >=195; aprovacao root exige relatorio de ensaio real do VPS (flags completas, fixture DB ausente, digest exato, build ativa, fila quieta, acessos retirados), PAM pacote/politica/ingresso, nenhuma porta externa. Marker ainda nao criado, escritor do relatorio smoke QA a implementar; nao habilitar ate 195/196 aprovadas e smoke real. 277 testes sites (12 skips), 24 protocolo/conexao, 19 release (1 skip) aprovados, PHP envelope fixture aguarda CI. 195 liberada para CI apos prova da 194. Mantenedor so podera fazer testes em 30/12/2026; continuar nuvem sem pedir acoes hoje.

## Correcao do ambiente de homologacao SFTP - build 000194

193 publicada SHA bfa56151a8890911bef9d6ca1b092d71b4964ad4, CI fase01/fase04 falhou no ensaio real de candidato sshd; Debian 13 nao tinha /run/sshd apos instalacao de pacote no container sem systemd. Corrigido preparo do diretorio root 0755 somente no container CI. Runner Ubuntu antigo pode nao suportar PAMServiceName/PerSourcePenalties: teste do candidato agora distingue somente erro de recurso nao suportado em distro anterior, sem dispensar Debian 13 nem falha de outra natureza. Diagnostic explicito se falhar. Ensaio real PAM senha/chave ainda nao executado, obrigatorio no CI Debian. Nenhuma alteracao de VPS ou seguranca relaxada. QA continua build 192 ativa e saudavel 19h11. 194 substitui 193 reprovada, sem instalar 193.

## Lifecycle SFTP misto e contrato de migracao Python - build 000193

Lifecycle root misto com locks existentes, identidade de todas as contas, envelope vinculado fingerprint, CAS e rollback/registro apenas digests, chroots/mounts/daemon loopback dedicados e prova sshd -T por usuario antes de iniciar. PAM exclusivo agora pre-requisito instalado uma vez por manutencao root explicita; worker nunca escreve /etc/pam.d, arquivo fica inerte quando todos usam chave. Confere pacote libpam-pwdfile e caminho/integridade, senha Unix bloqueada (passwd -S) e politica administrativa sshd/PAM inalterada antes/depois; bootstrap prepara apenas politica e par de ingresso, nenhum daemon/porta. Projecao de status/worker/UI ainda nao ligados a mixed (legacy permanece). Adicionado ensaio real OpenSSH+PAM em CI Debian 13 descartavel, com usuarios ficticios, senha bcrypt de fixture, upload/download, negacao cruzada, senha/chave sem fallback, troca/revogacao, shell negado e SSH admin preservado. Nao executar smoke na VPS; pacote PAM ausente no executor local, teste real aguarda CI. Referencias primarias: https://packages.debian.org/trixie/amd64/libpam-pwdfile/filelist e https://sources.debian.org/src/libpam-pwdfile/.

Python schema6: contrato puro de plano por digest de inventario e schema5 exato, integridade/foreign_keys, ALTER TABLE runtime DEFAULT php em transacao unica, compara todas as linhas/domínios e fingerprints PHP antes/depois, recusa drift, gatilhos desconhecidos e replay; sem CLI/migracao automatica, arquivo database/ preservado. Ainda precisa de manutencao root/worker revisada, backup, prova das duas revisoes compativeis e TOTP separado. 275 testes sites locais (12 skips), 23 protocolo/conexao e 19 release (1 skip) aprovados; CI real SFTP/PAM pendente. 192 publicada SHA 65a1e5963cbae3ebad155091c0535da8e5b77d50, quatro PR e tres push CI success. 192 ativa confirmada 19h11 pelo login HTTPS, healthz 200 e site teste 200; build 193 liberada para CI.

## Remocao Python e transacao de arquivos SFTP misto - build 000192

Remocao Python ligada ao fluxo root com confirmacao existente, prova runtime/preparo/fingerprint e Nginx canonico sem pool PHP, desativa Nginx e unidades exatas, copia privada duravel/inode-byte exata antes de retirar env/manifests/unidades, verifica socket vazio e UID inativo antes de quarentena. Preserva certificados e arquivos, desativa apenas renovacao propria e DNS comprovadamente gerenciado pelo mecanismo existente. Falha parcial fica review sem replay; retomada legada continua exclusiva PHP. Rascunho/rollback/preparo desconhecido recusado; UI de publicacao Python ainda bloqueada. 267 testes sites (12 skip) e 19 release (1 skip) passaram incluindo remocao sintética e falha antes de desativar. QA Linux real pendente.

SFTP misto: CAS registro 1/2 com digest, arquivos exatos sshd, chaves, units, password 0600 e PAM dedicado, daemon parado e candidato obrigatorio; rollback em memoria por arquivos exatos, journal somente digests e candidato sshd sem hash, nenhum arquivo de hash nos historicos, detecta temporario interrompido. Switch chave/senha/volta, rollback, colisao PAM e preservacao de sshd admin comprovados em fixture local. Ainda sem conexao daemon ou alteracao PAM real. Integrar lifecycle/worker/pacote e teste de senha real depois. Usuario solicitou em 29/12 as 18h24 o checklist final apenas das validacoes nao realizadas; registrado em docs/reports/QA_VALIDATION_TRACKER.md, atualizar a cada fase e entregar somente apos implantacao. 191 publicada SHA 38ca1cb7e38e2c9663280197000db3484e1867f1; quatro PR e quatro push CI success, 191 ativa confirmada 18h47 pelo login HTTPS, healthz 200 e site teste 200. Build 192 liberada para CI.

## Sequenciamento Python e credencial SFTP por site - build 000191

Fluxo worker distingue PHP legado (etapas e fingerprint preservados) de Python (reserva, runtime, DNS, HTTP, SSL, concluido); local termina apos runtime. Journal aceita runtime e capacidade, sem repetir mutacao incerta; retry exige nova confirmacao e prova independente de preparo/unidades/configuracao restaurados. Inspecao root valida manifesto e prepara/HTTP/TLS exatos, sem pool PHP para Python. Cloudflare automatico confere fingerprint em leitura e escrita antes da API, exige runtime verificado para Python, CLI direto legado continua PHP. Adaptadores runtime/HTTP/SSL ligados ao runner; status agent/PHP/JS inclui preparando Python e insuficiencia de memoria. UI de cadastro/publicacao Python ainda bloqueada: migracao, dependencias, remocao e duas revisoes capazes de runtime/rollback precisam ser homologadas antes. Teste real worker/systemd/Certbot pendente.

SFTP: registro misto v2 inerte com escolha exclusiva por usuario, v1 normalizado sem migração e projecao key-only byte-exata; registro senha contem somente digest de hash bcrypt e metadados de identidade, sem hash ou plaintext. Projecao password file 0600 e PAM exclusivo; leitura privada verifica digest, owner, modo, link, arquivo canonico e hash somente para usuarios selecionados. Ingresso RSA3072 OAEP exclusivo SFTP, payload purpose+slug+fingerprint+hash, teste criptografico real com chave descartavel, sem token/chave compartilhados ou credencial real. Sem alteracao PAM, shadow, daemon, worker ou UI; integracao transacional, pacote e smoke ainda pendentes. Nao reter hash antigo nos diarios/status; staging privado apenas ate resolver commit/rollback e limpeza verificada. 257 testes sites (12 skip), 23 testes protocolo/conexao e 19 release (1 skip) aprovados; socket Unix real proibido pelo sandbox local, validar CI. PHP fixture aguarda CI (PHP nao instalado local). 190 publicada 2b4f19a73d033959f08fb92f5a7fc2868bb21ec1, quatro PR e tres push CI success, 190 ativa confirmada as 18h22 por login HTTPS, healthz 200 e site teste HTTPS 200; 191 liberada para CI.

## Adaptadores HTTP/HTTPS Python - build 000190

Transacao HTTP Python separada: um arquivo Nginx e link canonicos, journal vinculado ao runtime/fingerprint, preflight root com locks, inventario e capacidade, sem pool ou reload PHP; probe inicial por rota de starter derivada do fingerprint, socket Unix e todos os aliases/familias, SQLite transicao sob UID painel, rollback exato ou review. Starter WSGI/ASGI antigo preservado para preparo manual. Adaptador TLS usa Certbot e journal existente com prova HTTP Python exata, HTTPS/certificado/SANs, nonce ACME root e redirect por alias; probe inicial adicional do app, renovacao posterior independente do codigo/processo/socket do usuario via prova de unidades e conta e nonce ACME servido tambem em HTTPS. Hook existente distingue runtime, preserva caminho PHP. Ainda nao ligados ao fluxo automatico nem migracao/instalacao de dependencias; QA real de Python pendente. 239 testes sites locais (12 skip) e 19 integracao (1 skip) aprovados, incluindo identidade de alias em ordem divergente, rollback, probe de starter e renovacao independente. 189 publicada SHA c0dcabdeaa3c789faa5a74f1db71658c2d135245, quatro PR e tres push CI success; 189 ativa confirmada 18h11 por login HTTPS build 189, /healthz 200 e site teste HTTPS 200. 190 liberada para CI.

## Runtime Python e orcamento compartilhado - build 000189

Manifesto canonico de runtime vinculado ao fingerprint, prova de conta/app/env/socket/unit schema 6, conta configuracoes ativas mesmo com site reservado e recusa orfaos, unidades externas, manifestos legados ou review. Capacidade PHP usa snapshot combinado verificado com maximos de Python, reserva 320MiB e sem swap. Preparo vinculado ao fingerprint e journal root, cria app/venv como UID do site e exige prova antes do socket. Transacao de socket de app ja preparado escreve unidades exatas, prova probe/servico e suspende app inicial preservando socket, rollback comprovado ou review sem replay; CLI root explicita, sem entrada publica/Nginx. Registros novos sob estado hosting ja gravavel pelo worker, legado recusado sem adocao. Plano APT separado somente leitura aceita proposta de upgrade coordenado dos quatro pacotes Python 3.13 dentro da revisao Debian 13, hash exato, recusa outros upgrades/remocoes/downgrade; executor e confirmacao ainda pendentes. SFTP senha/chave: candidato de politica por usuario com PAM exclusivo, hash bcrypt custo 12, penalidades por origem e sem fallback de metodo; OpenSSH 10 Debian real verificou configuracao efetiva em ambos os usuarios, sem iniciar daemon. Ainda sem registro/credencial/worker/alteracao PAM reais. 223 testes sites locais (12 skip), 19 integracao (1 skip); 188 passou 4 PR e 3 push CI success e autoinstalacao confirmada as 17h53 pelo rodape do login HTTPS, /healthz 200 e site teste HTTPS 200; sessao admin expirada, status autenticado nao conferido. 189 liberada para CI apos prova de versao ativa.

## Identidade de runtime e compatibilidade aditiva - build 000188

Codigo aceita inventario 5/6 em autenticacao, backup e consultas de site; nenhum schema alterado. Runtime php legado mantem fingerprint, Python WSGI/ASGI vincula escolha a identidade root/PHP, cadastro Python somente com schema 6 futuro, adaptadores PHP recusam publicar/remover Python. Proposta documentada em docs/decisions/python-runtime-inventory.md, migracao separada exige TOTP, backup, integridade, revisao de rollback compatível e sem replay. Testes Python/SQLite de ambas versoes e fingerprint cruzado, PHP fixture CI aprovado; nenhuma ativacao real. 187 autoinstalada as 17h35, navegador cloud confirmou status instalacao verificada, site teste HTTPS mantido e proxima busca 17h49; 4 PR e 3 push success.

## Fundacao Python automatico - build 000187

Plano puro WSGI/ASGI para dominio/subdominio/alias, socket Unix por site, CPU/RAM limitadas, HTTP ACME e HTTPS com redirect, sem pool PHP nem exposicao de app/venv. Admissao mista soma maximos PHP e Python com reserva 320MiB e sem swap; ainda falta ligar inventario verificado e fluxo automatico. QA 185: Python base instalado, venv/gunicorn/uvicorn ausentes; capacidade e estado limpo aprovados, simulação APT recusada porque exige atualizar quatro pacotes Python 3.13 ja instalados. Nao alterados; definir manutencao explicita e segura antes de instalar, nao enfraquecer guardas. 186 aprovada nos oito workflows e autoinstalada as 17h19, confirmada pelo navegador cloud (status instalacao verificada, proxima busca 17h34, site HTTPS existente e aba SFTP disponiveis); cloud/PC sincronizados; prova real de sandbox: host 1 bind, worker 2 visoes; stop resultou host 0/worker 0 e diretorio vazio, fixture limpo; limite exato para retomada cf-teste comprovado sem excluir dados, usuario deve confirmar TOTP na nova build. Proximas etapas: contrato de stack persistente e migracao revisada separadamente (atualizador QA preserva esquema), preparacao/probe/transacao HTTP+SSL+remocao, gerenciar codigo de app privado. 187 prepara fundacao sem mudar publicacao PHP existente; 207 testes sites (12 skips), 19 integracao (1 skip), homologacao QA e CI pendentes.

Novo pedido do mantenedor: SFTP com escolha individual por dominio/subdominio, senha OU chave SSH Ed25519. Chave recomendada e padrao; senha opcional com TOTP para configurar/revogar, credencial nunca em claro na fila/log/Git, hash protegido, protecao de tentativas, modo SFTP exclusivo sem shell/forwarding e prova de que nenhuma senha de hospedagem funciona no SSH administrativo. Nao liberar porta externa antes da homologacao e autorizacao especifica. Nao ativar senhas reais ate validar integracao e isolamento.

## Retomada segura da remocao - build 000186

Retomada somente para falha anterior de renovacao antes de mutar fonte: diario root review exato, configuracao HTTP desativada e backup canonico, socket ausente, UID inativo, certbot lock, linhagem e renovacao original por hash/inode; DNS e arquivos preservados. Nova confirmacao do dominio + TOTP no painel; worker nao repete em caso incerto. Nenhuma remocao real autorizada implicitamente; aguarda CI e confirmacao pelo mantenedor. Testes de limites e protocolo locais passaram. 185 instalada automaticamente as 17h04, SQLite ok, HTTPS painel/teste e tres timers ativos; CI quatro PR e tres push success. Ensaio worker real criou fixture novo e ficou em review ao montar: namespace protegido mostra duas projecoes do mesmo bind, PID1 mostra uma, inodes correspondem. Rollback exato e aposentadoria do fixture comprovados, registry ready e daemon fechado. 186 usa leitura do mountinfo do PID1 systemd, sem entrar no namespace, ainda rejeita mount real sobreposto, verifica inode e flags, logs guardas sem dados do pedido. 202 testes site locais (12 skip) passaram; protocolo agent passou, dois testes AF_UNIX indisponiveis no sandbox cloud (CI Debian exigido); reteste do worker pendente apos atualizacao.

## Interface SFTP protegida - build 000185

Aba SFTP por dominio/subdominio, apresenta usuario isolado e fingerprint, cadastro/troca/revogacao de chave publica Ed25519 com confirmacao TOTP, fingerprint inventario e estado GET automatico por sessao. Informa limite QA loopback; nao promete acesso externo. Indisponivel ate worker homologado. Contrato PHP com SQLite em memoria passou (grant/revoke, chave invalida, dominio errado, rascunho, prova distinta); lint dos trechos novos de rota e tela, teste GET JS e rota Nginx passaram. 184 instalada automaticamente as 16h49. Recuperacao do ensaio inicial comprovada; novo ensaio de duas contas passou upload, isolamento, chave incorreta, shell/symlink negados e revogacao. Worker habilitado, registro vazio, consulta agent ready, timer ativo e porta fechada. 185 inclui correcao do desligamento de renovacao SSL: sandbox systemd impede rename entre mounts separados; copia privada duravel e byte-exata antes da retirada do arquivo original, sem remover certificados. Regressoes de copy/unlink e erro passaram. Operacao de teste anterior em review ainda exige recuperacao especifica; arquivos preservados. CI completa e instalacao QA pendentes.

## Bootstrap condicionado do worker SFTP - build 000184

Bootstrap root permitido somente apos relatorio QA completo de duas contas e inventario vazio, verifica release ativa, unidades exatas e timer condicionado a fila; sandbox com caminhos delimitados, metadata root:agent sem chave privada. Nao inicia sshd nem abre porta. 183 inclui correcoes de arquivos/dominio, testes locais PHP e protocolo passaram. 183 autoinstalada as 16h34 (transacao done sem job manual, SQLite ok, HTTPS dos dois sites 200). Listagem e leitura reais via fila PHP do fixture passaram. Ensaio SFTP 183 parou antes de abrir daemon: systemd muda What do bind ativo para dispositivo de bloco, mas inode e flags coincidiram. 184 valida unidade exata mais prova real de inode/flags para bind ativo; inclui recuperacao estrita de grant inicial de dois fixtures, preservando arquivos em quarentena e registro. Sem reteste/ativacao de worker ainda; CI exata 183 passou quatro workflows PR e quatro push. 29 testes SFTP e 19 integracao (1 skip) locais passaram.

Pedido do mantenedor 29/12: Python deve estar disponivel por padrao para dominios e subdominios; quando escolhido como stack, preparar e ativar aplicacao isolada automaticamente no cadastro, respeitando a capacidade da VPS e preservando sites PHP/estaticos. Implementacao e homologacao pendentes.

## Operacoes de arquivos e dominios - build 000183

Mantenedor encontrou operacao recusada/worker indisponivel. VPS180 timer/worker e fila ativos, listagem real nao destrutiva do fixture passou; log agente invalid_request. Normaliza apenas caminho absoluto da pasta public do site selecionado e caminho relativo valido; recusa travessia/outro site, confirma host exato mesmo URL colada sem caminho/porta, mensagens de validacao/fila ocupada especificas. Resultados Arquivos/SQLite atualizam so o bloco, sem apagar formularios. CI e teste real pendentes.

## Contrato e fila SFTP - build 000182

180 autoinstalada com saude preservada. Agente aceita apenas grant/revoke exatos, slug/fingerprint e chave publica Ed25519 canonica, fila exclusiva e bloqueio de atualizacao concorrente. Worker root sem replay, somente mutate fixo e metadata de fingerprints, indisponivel ate bootstrap apos ensaio QA. Sem ativar servico ainda; falta bootstrap e tela TOTP.

## Ensaio QA descartavel SFTP - build 000181

CLI root confirmada somente release QA instalada, banco de fixture separado, duas identidades .test unicas, teste upload/UID real, acesso cruzado/chave errada/symlink/shell negados e revogacao mantendo outra conta. Quarentena preserva arquivos de ensaio e apos sucesso UIDs aposentados; falha conserva estado para revisao, nada em sites reais/DNS/SSH administrativo. Ainda nao executado na VPS; CI e homologacao pendentes.

## Ciclo de vida transacional SFTP - build 000180

Coordenador root confirmado com lock manutencao/conta, manifesto/fingerprint real, historico duravel e commit CAS depois da prova de runtime. Para daemon dedicado, desmonta/reprojeta/inicia apenas binds public, valida chaves e OpenSSH, reverte estado anterior em falha, bloqueia replay se review. CLI limitada QA loopback. Testes sinteticos de commit/rollback/review; falta teste real duplo e integracao UI/TOTP.

## Adaptadores systemd SFTP exclusivos - build 000179

Build178 instalada automaticamente, SQLite/HTTPS e servicos verificados. Adaptadores root para criar chroot novo, iniciar/parar mount verificado e daemon loopback exclusivo; valida FragmentPath/cgroup/PID/listener, recusa sessoes ativas e desmontagem nao confirmada. So rotina fixa dedicada, nao altera SSH administrativo ou firewall. Sem ativacao real; falta coordenador transacional e prova end-to-end.

## Compatibilidade da politica OpenSSH - build 000178

CI Fase01 da 177 recusou representacao de subsystem pelo OpenSSH runner. Normaliza exclusivamente whitespace na saida efetiva, sem aceitar argumentos extras ou flexibilizar valores/usuarios. Teste real Debian 13 e regresao de whitespace/argumentos passam. CI exata da 178 e instalacao auto pendentes.

## Validacao OpenSSH SFTP dedicada - build 000177

Chave Ed25519 de host exclusiva, nunca substituir chave existente; par verificado via ssh-keygen -y, root e confirmacao para gerar. OpenSSH -G real valida politica efetiva de bind loopback, usuarios exatos, chroot, sem senha/shell/forwarding; -t/-T antes de ativar servico. Testes locais com OpenSSH real e chaves descartaveis; ainda sem gerar chave ou iniciar daemon na VPS.

## Projecao transacional dos arquivos SFTP - build 000176

Configuracao dedicada, chaves e unidades exatas somente apos daemon parado e candidato validado. Journal privado com SHA/modos, backup staged antes, recusa recursos externos, rollback reverso de falha parcial e estado review em incerteza; sem alterar SSH administrativo, montar ou iniciar servico real. Testes descartaveis de inclusao, rotacao, revogacao e rollback.

## Identidade SFTP e guarda de remocao - build 000175

Preflight independente do inventario/fingerprint e manifesto ativo, UID/GID real e arvore public verificada; revalida registros SFTP existentes, nome mount com systemd-escape e bind exato sem mounts aninhados. Impede exclusao enquanto houver chave, chroot, unidade ou registro SFTP. Sem ativacao do daemon, proximo adaptador transacional de servico e teste local de duas contas.

## Inventario SFTP protegido - build 000174

Atualizacao automatica real 173 homologada em 29/12: transacao sem job manual concluida, SQLite e HTTPS preservados, cloud/Windows sincronizados. Usuario quer avisos somente apos novas atualizacoes validadas; desenvolvimento continua cloud. SFTP agora tem registro 0600 atomico compare-and-swap sob lock e projecao privada exata de chaves, unit e binds, recusa symlink/hardlink e mudancas inesperadas. Sem daemon ativado; proximo adaptador de ciclo de vida e prova local de duas contas. Depois do modulo cron/agendamento, permitir frequencia e horario diario noturno de atualizacao.

## Diagnostico de atualizacao automatica - build 000173

Prioridade do mantenedor: desenvolvimento e homologacao sem PC antes de 17h20. Diagnostico root legivel apenas ao agente projeta resultado/horario sem credenciais, espaco insuficiente adia consulta com margem, fila ocupada preserva outras operacoes. Painel mostra ultima verificacao; selecao antiga nao permite instalar build ja ativa/superada. Guia operacional de QA. Build172 em homologacao; 173 deve servir como primeira atualizacao automatica apos opt-in TOTP.

## Worker automatico QA - build 000172

Mesmo servico systemd independente, condicao OR via drop-in exato somente apos opt-in, sem daemon adicional. Estado root 0640, marcadores de habilitacao e bloqueio durante operacao, fila manual prioritaria, check 15 min, protecao de disco e tentativa duravel antes de deploy. Falha ou interrupcao bloqueia repeticao. UI distingue busca de instalacao e destaca build ativa. Painel oferece ativar/desativar via TOTP, status de busca/instalacao/pausa e proxima checagem. 5 testes runtime locais passaram; CI PHP/root e ativacao real pendentes.

## Status ao vivo - build 000171

Usuario solicitou atualizacao automatica do status. Sites e atualizacoes QA consultam GET autenticado a cada 5s enquanto pendente e 30s em repouso, pausam aba oculta/edicao/submissao e preservam formularios. Sem repetir POST, CSP nonce e connect self, resposta vinculada a aba. Teste JS local de GET, preservacao de formularios, aba oculta, foco e submissao passou; CI PHP pendente.

## Politica de atualizacao automatica QA - build 000170

Usuario solicitou modo automatico depois do sucesso real da build168 e relato de sucesso da selecao169. Politica opt-in, intervalo minimo 15 minutos, margem disco, estado duravel antes da mutacao, pausa apos falha/interrupcao e impede repeticao da mesma revisao. Sem ativacao ou agendador real ainda; falta worker independente e tela TOTP. Incluidos modulos de inventario SFTP e politica auto no pacote.

## Inventario SFTP e unidade dedicada - build 000169

Identidades canonicas, UID/GID e fingerprints vinculados ao site, rejeicao de duplicatas; rotacao/revogacao sem alterar outro registro, inventario vazio nao inicia daemon. Unidade dedicada somente loopback com dependencia dos binds exatos e validacao sshd -t. Sem gravacao real, host key ou ativacao; falta adaptador root e teste Linux de duas contas.

## Atualizacao simplificada - build 000168

Busca build posterior aprovada via fila read-only, sem TOTP para consulta; resultado root vinculado a sessao e revisao, botao Atualizar QA com confirmacao e TOTP unico. SHA manual fica em avancado. Pacote sempre revalidado pelo worker. CI e nova tentativa real pendentes.

## Descoberta de build aprovada - build 000167

Cliente GitHub consulta recentes execucoes base push bem-sucedidas e verifica integralmente CI, artefato, SHA/digest/BUILD antes de indicar uma versao posterior. Busca nao instala nem altera VPS. Usuario quer evitar colar SHA manual em toda atualizacao. Falta projecao por worker e botao TOTP.

## Permissao da atualizacao independente - build 000166

Primeiro deploy real via painel job 54cbb7de-ec4b-f63f-8e5a-80dbd9f1b6ba baixou build164, fez backup e tentou trocar; services PHP/metrics/health recusaram arquivos gerados sob umask0077. Rollback automatico comprovado, QA161 ativa. Stage normaliza somente codigo aprovado para diretorios0755 e arquivos0644 (executaveis preservados), root:root, sem alterar segredos ou backups. Regressao POSIX umask0077. Aguardar CI e nova autorizacao TOTP. Usuario quer lista de builds aprovadas em vez de SHA manual, depois desta correcao.

## Mount persistente SFTP - build 000165

Plano canonico de unidade systemd exclusiva por site para bind public, flags de seguranca e nome escapado. Sem ativacao real. Credencial GitHub QA cadastrada pelo usuario 14:49, job done; VPS baixou e verificou build164 via HTTPS e CI, usuario orientado a autorizar implantacao TOTP.

## Bootstrap QA homologado - build 000164

QA 161 implantada apos CI, backup privado e sites existentes preservados. Bootstrap exigiu path explicito sob python -I, corrigido nos CLIs. Timer independente ativo, chave ingresso privada 0600/publica0644, qa.info enabled true configured false. Nenhuma credencial externa gravada. Usuario instruido a criar fine-grained Actions Read/Metadata Read repo vps-control e cadastrar diretamente no painel com TOTP. Aguardando confirmacao.

## Projecao public SFTP - build 000163

Bind exclusivamente public em chroot root-owned, verifica inode/device/mount ID, flags rw,nodev,nosuid,noexec, recusa mounts aninhados, desmontagem sem lazy/force e rollback validado. Ainda sem daemon, montagem real ou acesso publico; testes sinteticos.

## Plano SFTP isolado - build 000162

Daemon separado apenas loopback para homologacao, porta alternativa, AllowUsers exato, chroot por UID/site, somente public, chave Ed25519 canonica sem opcoes, sem senha/shell/forwarding, sem links. Nao altera SSH administrativo nem firewall. Falta operacoes root/mount, gestao TOTP e teste real isolado. QA updater 161 aguardando CI.

## Aba de atualizacao QA via GitHub - build 000161

Pagina atualizacoes separada, configure token fine-grained por envelope RSA dedicado e TOTP, confirme SHA exato + TOTP para enfileirar, status HMAC vinculado sessao, nenhum segredo exibido. Worker independente requer bootstrap e CI. Sem token real, deploy real ainda pendente. Testes sintaxe/conversao PHP.

## Bootstrap independente QA - build 000160

Instalador root explicitamente confirmado, verifica manifesto ativo, cria estado root:agent e par de ingresso dedicado, unidades exclusivas e timer condicionado a fila. Reversao de unidades novas em erro. Nenhum token real ou SSH aberto. Falta UI TOTP e homologacao. Usuario pediu redesign visual final com kit CDNS e referencia DialHost (categorias/atalhos e resumo de conta; paginas separadas).

## Fila de atualizacao QA independente - build 000159

Protocolo estrito qa.submit/info/status, exclusao mutua com outras filas, service/timer independente fora do stop_panel, journal e resultado root, envelope cifrado e SHA exato, sem replay. Unidade condicionada a pedido para evitar consumo ocioso. Falta bootstrap, UI TOTP e homologacao.

## Transacao de atualizacao QA - build 000158

Download verificado, stage privado e build crescente; lock de manutencao, fila vazia, inventario release/agent exato, backup SQLite root, atualizacao reversivel panel/agent, verificacao dos recursos e credenciais por identidade, rollback comprovado ou review. Ainda nao vinculado ao worker independente; nenhum deploy via GitHub executado. Teste stage CI Linux.

## Credencial QA exclusiva - build 000157

Ingresso RSA separado, envelope cifrado, armazena token fine-grained read-only em root0600 apos verificar repo e Actions, nao sobrescreve, nunca inclui segredo em argumento ou log. Nenhuma credencial real criada; falta integracao UI e worker independente. Teste POSIX de permissao CI.

## Cliente GitHub QA - build 000156

Cliente HTTPS host fixo, token fine-grained apenas em header API, lista CI e download oficial com redirect CDN Azure GitHub validado e sem Authorization, limites de bytes e checksum. Evidencia redirect real e rede VPS HTTPS verificadas. Repo configurado PUBLICO (corrigido entendimento anterior; usuario consultado sobre privacidade, sem mudar visibilidade). Nenhum novo token gravado. Testes sinteticos.

## Politica de release QA pelo GitHub - build 000155

QA 154 implantada e remocao local dotqa-publish01.test via fila validada (quarentena, UID aposentado, inventario/alias excluidos, sites anteriores intactos). Cf-teste preflight publico passou, DNS legado preservado, aguardando usuario excluir com TOTP. Politica pura de update valida repo/branch/SHA/workflows PR+push, artefato unico com digest, ZIP encapsulado, checksum TAR e paths/REVISION/BUILD limitados. Sem token ou deploy real. Usuario pediu depois dos modulos trava RAM 1GiB, dominio principal e prefixo de subdominio, usuarios SFTP isolados conforme capacidade.

## Fixture do horario local - build 000154

CI base 152/153 falhou porque smoke copiava lista explicita e faltava DisplayTime.php. Incluido na fixture de painel e na instalacao legada de dashboard. Nenhum teste desativado. Atualizacao desenvolvida na nuvem.

## Checkout Git na nuvem - build 000153

Clone privado feature/lite-qa validado no Linux cloud, leitura Git funciona e testes portateis da remocao/worker aprovados. Push CLI direto pede autenticacao; publicacao por conector GitHub, sem force, commit e SHA verificados. Deploy da VPS ainda depende de mecanismo dedicado, menor privilegio e autorizacao. QA 146 permanece ativa; CI 152 e teste real de remocao pendentes.

## Exclusao pelo painel - build 000152

Acao Excluir site na listagem exige texto exato do dominio principal, confirmacao, TOTP e fingerprint root. Aviso de aliases, quarentena e DNS externo preservado; em review/running oculta repeticao. Teste PHP de identidade e renderizacao local; homologacao real descartavel pendente.

## Fila de remocao - build 000151

Protocolo remove estrito exige slug/fingerprint/dominio principal, job UUID e CLI fixa. Worker projeta etapa removal e review, nunca repete mutacao interrompida. Testes contrato e fila POSIX CI. Falta formulario TOTP e teste descartavel.

## Transacao de remocao publica - build 000150

Integra prova dos recursos HTTP/TLS, trava Certbot, DNS ownership, desativacao reversivel, espera UID, quarentena privada, aposentadoria da conta, commit exato SQLite e journal review em erro. Bloqueia runtime opcional e publicacao incerta, nao remove certificados, nao exclui DNS externo. CLI root apenas, sem UI nem teste real. Validacao local e CI Linux.

## Horario do painel - build 000149

VPS QA timezone America/Sao_Paulo e NTP sincronizado comprovados as 14:03. Usuario pediu ajuste; UI converte horarios de painel/saude/sites para Brasilia, mantendo UTC no armazenamento, auditoria, backup e calculo de expiracao. QA 146 homologada 14:02; margem RAM oscilante em torno de 640 MiB impede retry prematuro.

## Remocao DNS por propriedade - build 000148

Preflight read-only valida todos registros privados exatos e zona, conta registros externos preservados, nao adota registros com ID diferente e recusa divergencia antes de DELETE. Sem journal nao consulta Cloudflare. Mutacao so explicitamente confirmada dentro da futura transacao root. Testes sinteticos; nenhuma remocao real.

## Renovacao TLS e remocao protegida - build 000147

Modulo verifica linhagem Certbot gerenciada, webroot exato e ausencia de hooks externos; travas nativas do Certbot nos tres diretorios, move apenas metadata 0600 para backup root privado mesmo filesystem, journal e prova de inode. Certificados e chaves permanecem, nenhuma desativacao real; falta integracao na transacao de remocao. Testes sinteticos. QA 141 enquanto CI 146 pendente.

## Fixture de capacidade Linux - build 000146

CI Fase04 build 144 encontrou identidade de classe duplicada no fixture apos descoberta de testes que recarregam site_specs. Fixture agora usa SiteSpec da mesma referencia de PublicationTarget. Nenhuma protecao de runtime alterada. Aguardar CI completo.

## Motivo de capacidade na interface - build 000145

Falha especifica HTTP somente apos verificacao de rollback/ausencia de mutacao, motivo restrito capacity no journal e etapa http-capacity na projecao agent/PHP, mensagem objetiva. Retry ainda exige TOTP e prova root; motivo sai na nova tentativa. Testes locais e CI Debian antes de QA.

## Admissao de novos sites - build 000144

Conta workers dos pools ativos canonicos a partir de SQLite, journal root e bytes exatos, recusando configuracao desconhecida. Novo perfil preferencial 1 worker abaixo de 1 GiB, preflight revalida capacidade sob lock antes da mutacao. Sem reconfigurar pools existentes, swap excluido. Testes Linux CI e homologacao pendentes; falta motivo especifico para UI.

## Templates PHP leves compativeis - build 000143

Variante 1 worker preserva demais limites e bytes existentes no perfil 2. Reconhece somente journals HTTP completos e hashes canonicos, incluindo recuperacao, inventario, TLS e desativacao. Ainda nao seleciona perfil em producao; proxima etapa contagem verificada de pools e admissao antes de mutacao. QA 141 permanece.

## Admissao leve - build 000142

QA build 141 implantada e DNS confirmado. Terceiro site recusado antes de mutacao HTTP, RAM disponivel ~653 MiB vs 704 MiB exigidos. Uilian quer otimizar a VPS. Calculo puro de perfil 1 ou 2 workers preserva reserva de 320 MiB, 64 MiB por worker e nao conta swap. Nao integrado ainda; ver decisao 017. Pendencia: templates historicos, contagem segura e estado de falha especifico; homologar antes de nova tentativa.

## Consenso DNS publico e revisao recuperavel - build 000141

Uilian retry 13:36: DNS confirmado publicamente e journal HTTP review antes de qualquer Nginx/FPM/TLS (arquivos ausentes); resolver NSS da VPS alterna resposta inexistente enquanto 1.1.1.1 e Google confirmam IP. Publicacao publica agora usa DoH HTTPS fixo Cloudflare/Google, pergunta/owner/tipo exatos e consenso A/AAAA; divergencia/indisponibilidade fecha gate. HTTP/TLS review so permite nova tentativa expressa se adaptador root comprovar limite seguro (DNS incerto nunca). UI oferece verificar e tentar novamente. Testes sinteticos, sem mutacao real.

## Desativacao reversivel de hospedagem publica - build 000140

Plano de remocao reconstrui config canonica do IP aprovado sem depender de DNS vivo; verifica journals HTTP/TLS, hashes, pool e symlink exatos. Backup privado antes de retirar somente os dois arquivos gerenciados e link. Teste sintaxe/reload/UID, rollback sem sobrescrever destinos, journal disabled/rolled_back/review. Ainda nao integra SSL renewal, DNS, conta e inventario. Testes portateis e POSIX CI pendentes. Sem remocao real.

## Propagacao DNS automatica - build 000139

Retry real do usuario em uilian.cdns.dev.br criou A autorizado no Cloudflare e comprovou propriedade; plano API missing=[] mas resolver VPS ainda nao propagou e janela anterior marcou falha. Corrigido: checkpoint DNS wait com prazo persistente de 600s, continuacao mesma fila e apenas reconsulta read-only do DNS confirmado (nenhum POST repetido), status Aguardando propagacao, timeout permite retry seguro. Proxima etapa HTTP/SSL somente apos resolver IP exato. Testes de nao repeticao e deadline. Sem nova alteracao remota.

## Remocao transacional local - build 000138

Root adapter aceita apenas site local draft/reserved, fingerprint e job, locks manutencao/conta, sem runtime ou processos UID ativos; move pasta para quarentena root, marca manifesto retired preservando UID/slug, commit SQLite sob usuario do painel com FK e alvo exato. Journal root preserva estados preparing/quarantined/done/review. Nenhuma remocao publica ou permanente ainda. Testes portateis de identidade/aliases e UID, CI pendente. Uilian autorizou zona cdns.dev.br 13:25, plano uilian agora permitido; ultimo retry anterior falhou, orientado tentar novamente.

## Quarentena e UID aposentado - build 000137

QA 000135 implantada 13:22 apos CI quatro PR/base push aprovados, backup privado, HTTPS anteriores e token/allowlist preservados; agente projeta zona cdns.dev.br allowlist, uilian DNS failed permanece intacto. Mantenedor orientado autorizar zona/TOTP e tentar novamente. Inicio de remocao: mover somente raiz verificada, sem seguir symlinks, mesmo filesystem, destino root 0700, rejeitar mounts dentro do site, verificar inode e sincronizar. Manifesto aceita retired para manter UID/slug reservados sem bloquear novo dominio com slug distinto. Falta transacao completa e UI. Testes sinteticos; nenhuma exclusao real.

## Exclusao DNS com propriedade exata - build 000136

Primeira fronteira da remocao: metodo Cloudflare exige confirmacao, zona/site/IP/ID/TTL/proxy iguais a prova de propriedade, reconsulta antes e apos DELETE, preserva registro alterado ou preexistente com outro ID, resposta incerta exige revisao. Testes apenas sinteticos; nenhum DELETE real e nenhuma exclusao via painel ainda. Proximo transacao de remocao que desativa recursos exclusivos e guarda arquivos em quarentena privada, tombstone UID e inventario.

## Contraste de links - build 000135

Mantenedor observou links escuros no painel. Cores explicitas para links normais/visitados em tema claro e escuro, foco visivel e estado de navegacao preservado, nas telas Sites, admin e autenticacao. Teste de contraste numerico minimo 4.5:1 para fundos de conteudo, incluido no CI. Validacao local; aguardando homologacao junto das zonas DNS.

## Tela de zonas Cloudflare - build 000134

Aba integra zona sem exigir site, token cifrado/TOTP, lista modo scope e botao explicito para autorizar novos sites da zona legada reutilizando token existente. Nao cria DNS ao cadastrar zona. Uilian cadastrou uilian.cdns.dev.br na QA 131: conta/pasta isolada criada, status dns failed e plano read-only recusado devido escopo legado; site reservado preservado para retry apos autorizar zona. Nenhuma permissao real ampliada. Testes PHP locais e CI pendente.

## Fila e status das zonas DNS - build 000133

Registro de zona sem slug por envelope cifrado; promocao explicita do token legado por acao fixa sem transmitir credencial. Worker root verifica/escreve registry e projeta somente nome, ID, modo e legado (consulta paginada max15 por agente), sem ler tokens de outras zonas. Testes de protocolo; falta UI/rota TOTP, e homologacao sem ampliar legado QA automaticamente. Sem alteracao real.

## Registro privado de zonas e continuidade Git - build 000132

QA 000131 quatro suites PR/base push aprovados, pacote CI verificado e instalado 13:10; backup e dois HTTPS preservados. Cadastro local descartavel dotqa-publish01.test job 375a4236-141f-4007-b238-75837abfac97 concluiu, conta/pasta/UID e status confirmados, sem DNS/TLS. Registro root 0700 de zonas Cloudflare, token/config 0600 por ID, selecao zona mais especifica, legado intacto; promocao de allowlist explicitamente autoriza zona e reusa token sem copia. Testes sinteticos, falta contrato criptografado/worker/UI. Pedido 13:09: ao concluir etapas, continuidade Git/cloud sem PC, decisao 016 registrada.

## Artefato de build em todo incremento - build 000131

CI 128 quatro suites PR passou e Fase04 Debian 129/130 passou. Workflow base agora dispara tambem por BUILD, VERSION, agente e adaptadores de hospedagem, garantindo artefato do SHA de push (nao depender do merge sintetico PR) em cada build. Preparada homologacao QA com verificacao de ambos HTTPS, certificados, token e backups, teste local descartavel sem DNS. Aguardar CI 131 completo.

## Tentativa segura de SSL - build 000130

TLS diferencia rollback anterior a emissao (retry autorizado pode emitir), rollback apos certificado verificado (reusar a linhagem sem nova emissao) e ACME incerto (review, nunca repetir automaticamente). Verifica backup HTTP privado, journal, hashes e certificado antes de retomar, arquiva evidencia root. Inventario e orquestrador reconhecem apenas esses dois limites comprovados. Journal TLS ativo existente preservado no formato anterior. Testes POSIX especificos adicionados; sintaxe e testes portateis, CI Debian pendente.

## Tentativa segura de DNS e HTTP - build 000129

DNS executa plano API somente leitura antes de mutacao; erro de preflight ou propagacao confirmada permite retry expresso, erro apos chamada de escrita permanece review. HTTP recupera apenas quando inventario reservado e journal rolled_back canonico, arquivos/symlink/socket comprovadamente ausentes, servicos e DNS saudaveis. Historico movido atomicamente sob trava para pasta root privada antes de nova tentativa, sem apagar evidencia. Testes portateis, CI pendente. TLS retry ainda exige distinguir rollback e emissao incerta.

## Tela e cadastro automatico - build 000128

Cadastro exige confirmacao/TOTP uma vez antes de registrar e solicita fila publish; falha preserva rascunho. Tela lista pasta publica, etapa/SSL e tentativa apenas quando incompleto ou falha segura; remove etapas manuais, mantem integracao DNS dedicada. Site local sem DNS/SSL, HTTPS verificado nao recebe retry. Teste da tela adaptado. CI 124–127 quatro suites PR aprovadas; 128 testes locais e CI a verificar. Nao implantado.

## Contrato PHP de publicacao - build 000127

PHP gera fingerprint canonico igual ao root a partir de ID, instante, slug, dominio, ambiente e nomes ordenados. Consulta status autenticado por slug em lotes de 20, compara fingerprint, valida estado e etapa, nunca confia em retry enviado pelo browser. Cadastro inicial somente draft; retry somente falha comprovada ou cadastro incompleto sem journal. Teste PHP de interoperabilidade com hash fixo; falta rota TOTP e tela. Sem mudancas remotas.

## Status privado por hospedagem - build 000126

Worker projeta etapa/status/job/fingerprint em arquivo root 0640 por slug; agente expoe somente campos validados por lista limitada de slugs, sem credenciais, persiste apos expiracao do job. Marcador running com identidade permite sinalizar interrupcao como review sem repetir. Testes portateis do protocolo e CI POSIX pendente. Falta PHP/rota/UI.

## Fila de publicacao segmentada - build 000125

Acao estruturada publish recebe slug/fingerprint/retry booleano; worker executa CLI fixa com job UUID, uma etapa por timer. Continua somente se checkpoint root 0640 corresponder ao request exato, limpa marcador antes de mutacao, interrompido fica review. Sem argv de credencial; resultados limitados a estado/etapa. Testes de contrato e continuacao descartavel; falta status persistente por site, UI e homologacao. Sem alteracao remota.

## Orquestrador root segmentado - build 000124

Execucao de uma etapa por invocacao, target fingerprint verificado antes/depois, journal seguro e job imutavel durante continuacao. Reserva, DNS, HTTP e SSL chamam adaptadores fixos; registros DNS preexistentes podem pular criacao apos prova independente. Apenas propagacao DNS confirmada sem resolucao permite retry nesta etapa; falha incerta permanece review. Adapters verificam fingerprint dentro da manutencao. Testes simulados; falta ligar fila/worker/status/UI e recuperacao de rollback HTTP/TLS. CI 122 PR completo aprovado, 123 Fase04 aprovado. Sem mudanca remota.

## Evidencias da publicacao e SFTP planejado - build 000123

Adaptador somente leitura amarra alvo do SQLite ao fingerprint, verifica conta, DNS independente, journals e hashes HTTP/TLS e metadata do certificado. Nao altera VPS; prova viva continua obrigatoria nos adaptadores. Testes portateis de snapshot, identidade e DNS. Pedido 12:43: SFTP por usuario/site para FileZilla/WinSCP, decisao 015 documenta chroot root-owned, sem shell, arquivos public isolados, revogacao e testes, nao alterar SSH admin sem aprovacao.

## Fixture de release alinhada - build 000122

CI Fase04 118/119/120 aprovado; base Fase02 falhou porque fixture explicita de teste de release nao incluia quatro novos modulos obrigatorios. Corrigida fixture preservando exigencia do pacote completo e testes update/rollback. Nenhuma alteracao remota. CI pendente.

## Propriedade DNS verificavel - build 000121

Cloudflare registra somente ID de A/AAAA criado pelo painel e reconsultado com valor exato, vinculando ao inventario e zona em journal root 0600. Registros preexistentes/legados nao sao adotados; alteracao de ID/valor/TTL/proxy invalida remocao automatica. Nenhuma operacao DELETE ainda. Testes sinteticos, sem alteracoes remotas. Antes de PROD, recomendada revisao independente de seguranca pelo Codex com verificacao de isolamento, TOTP, tokens, firewall, exclusao e backups, conforme conversa 12:35.

## Escopo de zona Cloudflare - build 000120

Renovacao simulada do novo certificado QA cf-teste passou e gancho retornou renewed; timer ativo, site HTTPS preservado. Politica de token por zona distingue explicitamente allowlist legado de modo zona, recusa nomes fora do sufixo exato, zona filha mais especifica prevalece sem fallback apos recusa, rejeita aliases em zonas distintas nesta etapa. Nenhuma credencial existente ampliada; falta registro seguro de varias zonas/configuracao UI, journal de propriedade DNS e integracao fluxo.

## Diario privado da publicacao - build 000119

Build 000117 homologada na VPS QA apos todas as suites CI passarem; rollback HTTP preservado, nova ativacao pelo agente aprovada. PHP/SQLite do subdominio de teste servidos apos corrigir grupo do unico fixture index.php. DNS Cloudflare e SSL real validaram cf-teste.cdns.dev.br ate 29/03/2027, timer Certbot ativo. Credencial existente preservada sem leitura. Build 119 adiciona journal atomico root vinculado ao fingerprint e job, etapas pending/running/done/failed/review; falha incerta nao repete e apenas nova tentativa verificada retoma etapa. Falta ligar adaptador/worker/status/UI/remocao.

## Publicacao automatica por dominio - build 000118

Pedido 12:25: cadastro de dominio/subdominio cria conta/pasta, DNS Cloudflare, HTTP, SSL e renovacao automaticamente; botao unica tentativa se falha e exclusao segura de hospedagem/arquivos. Politica inicial de identidade vinculada ao inventario e sequenciamento fail-closed (local apenas reserva) adicionada, testes portateis. Decisao 014 define fluxo, token por zona, status persistente, retry e fronteiras de remocao. Ainda falta integrar adaptadores/worker, UI, remocao e homologacao; nao excluir sites atuais.

## Homologacao Python privada - build 000117

CI 000116: 112 testes Debian passaram, mas smoke Python antigo usava /run e comando sem venv, falhou com chdir do app real. Corrigida sem reduzir teste: fixture privada criada sob UID real pelo mesmo script de preparo, venv com pacotes oficiais, comando absoluto unificado entre unit, deploy e smoke, limpeza limitada ao CI descartavel. Workflow passa a instalar python3-venv e disparar com mudancas dos adaptadores. CI pendente; nao implantar ate todas suites aprovadas.

## Cloudflare real e tolerancia ao reload HTTP - build 000116

Token QA restrito, configurado pelo mantenedor via painel com TOTP; credenciais root 0600 verificadas. Agente criou apenas A cf-teste.cdns.dev.br autorizado, consulta API e DNS confirmaram. Ativacao HTTP inicial detectou 404 no probe imediatamente apos reload; transacao reverteu configuracoes, painel 8443 e site anterior continuaram saudaveis. Adicionada janela global de 12s para readiness HTTP, exige nonce exato e recusa redirecionamento/resposta divergente. CI pendente; recuperar journal rolled_back com backup e verificacao, repetir publicacao pelo agente e SSL apos deploy.

## Preparo Python privado por site - build 000115

Gerador usa interpretador copiado do venv com pacotes Debian (Gunicorn/Uvicorn, sem pip de rede) e entrada explicitamente limitada; sandbox so permite escrita na pasta data do site. Adaptador root prepara aplicativo inicial WSGI/ASGI e venv exclusivamente sob UID verificado de site reservado, ambiente root 0600, recusa sobrescrita e nao publica DNS, Nginx ou servico. Sintaxe e dois testes modelo locais aprovados; CI pendente. Falta transacao de ativacao, arquivo privado via painel, publicacao HTTP/SSL e testes QA. Nenhum pacote instalado nesta build.

## Componentes WSGI/ASGI - build 000114

Build 000113 quatro suites PR e base push aprovadas (artefato 18156506026), instalada na VPS QA com backup verificado. SSL existente adotado idempotentemente, metadata validada, roundtrip PHP/root e recusa de envelope invalido aprovados, credenciais reais ausentes e nenhum DNS alterado. Navegador autenticado confirmou aba Cloudflare e coluna SSL verificada; mantenedor avisado e aguarda configurar token. Iniciada fase Python: catalogo opcional instala python3-venv, Gunicorn e Uvicorn Debian, bloqueia unidade global Gunicorn, inventario so informa instalado com os tres pacotes; capacidade estima 192 MiB e 350 MiB disco. Doze testes de protocolo e politica de capacidade local aprovados; CI pendente. Nenhum pacote Python instalado nesta build.

## Reativacao isolada da chave de ingresso - build 000113

Correcao preventiva para reativacao/reparo via Python -I: acrescenta somente diretorio root do proprio instalador ao caminho de importacao antes de inicializar a chave de ingresso, mantendo idempotencia. Nenhuma alteracao remota. Builds 000108/109/110/111 quatro suites PR aprovadas; 000112/113 aguardam CI. Proximo: deploy agrupado, validar chave root, recusa de envelope invalido, interoperabilidade PHP, status SSL e aba autenticada, liberar configuracao ao mantenedor.

## Aba Cloudflare protegida - build 000112

Aba Cloudflare no painel autenticado, estado local nao revela credencial, campo password, zona/ID/site publico reservado, confirmacao e TOTP/CSRF; PHP cifra token com chave publica RSA OAEP e remove campo do POST apos processamento, fila recebe apenas envelope. Configuracao inicial nao altera DNS e recusa sobrescrita. Testes PHP de envelope/aba e sites-only aprovados (OpenSSL_CONF local XAMPP, sem alteracao global), CI pendente. Implantar agrupado somente apos CI completo, testar falha com token sintetico (sem gravar credencial nem criar DNS) e confirmar interface. Conta QA cf-teste reservada, DNS real ainda nao alterado.

## Fila Cloudflare cifrada - build 000111

Agente aceita operacao dns-configure apenas com slug/zone/id e envelope fixo de 512 caracteres, sem campo token; worker envia JSON cifrado por stdin ao adaptador root, sem logs/argv/saida, e preserva fila e status existentes. Instalacao/atualizacao com worker prepara par de chaves root idempotente. Onze testes de protocolo local aprovados; teste worker POSIX e CI pendentes; falta formulario, TOTP e exibicao de estado. Nenhuma alteracao remota.

## Configuracao Cloudflare root por envelope - build 000110

Fluxo Web futuro recebe apenas envelope cifrado, zona/ID e slug; root decifra via stdin, seleciona nomes da conta publica reservada do inventario, verifica conta, zona, registros e conflitos, grava credencial e allowlist somente root 0600. Configurador terminal reutiliza mesma fronteira e mantém confirmacao. Testes portateis e interop PHP/OpenSSL POSIX preparados. Sem alteracao remota. Falta integrar fila, TOTP/CSRF, aba e inicializacao de chave.

## Ingresso criptografado Cloudflare - build 000109

Em 29/12 11:45 o mantenedor solicitou configurar token Cloudflare via painel em vez de terminal. Novo modulo root para gerar par RSA 3072 (privada 0600, publica 0644), conferir par existente, recusar arquivos inseguros e decifrar envelope OAEP de 384 bytes por stdin OpenSSL, sem token em argumentos/log. Teste portavel do formato de envelope; falta interop PHP/Linux, integracao fila, worker e UI TOTP/CSRF. Token real nao solicitado no chat. Conta de teste cf-teste.cdns.dev.br reservada e nome aprovado para DNS automatico pelo mantenedor; nenhuma alteracao DNS. Proxima etapa: root configure a partir de envelope, operacao agente e formulario autenticado. Nenhuma alteracao de chave real nesta build.

## Status SSL no painel - build 000108

Operacao estruturada somente leitura hosting.tls-status, lotes de ate 40 slugs validados e arquivos root 0640; retorna hash de nomes, instante de verificacao e validade. PHP compara inventario de dominios e exibe verificado/expirado/nao verificado, sem afirmar disponibilidade continua. Nao le chave nem certificado privado. Dez testes de protocolo e PHP sites-only aprovados; dashboard completo depende de PHP 8.4 Linux (Windows 8.0 sem array_is_list); CI pendente. Implantar de forma agrupada (agente mudou); executar nova adocao idempotente QA para publicar metadados sem reemissao. Cloudflare depende autorizacao de nome e token via configurador seguro. Nenhuma alteracao remota.

## Metadados de SSL verificado - build 000107

Apos ativacao/adocao/renovacao TLS aprovada, o root publica somente slug, nomes, instante de verificacao e validade em arquivo root 0640 legivel pelo grupo do agente, fora do SQLite e da pasta do site. Status e evidência historica, nao disponibilidade continua. Testes de validade e caminhos adicionados; CI pendente. Proximo: operacao estruturada agente e UI de SSL, deploy agrupado apos CI. Nenhuma alteracao remota.

## Configuracao segura Cloudflare - build 000106

Configurador root interativo recebe token sem eco e sem argv; valida nomes reservados, recusa vhosts existentes, consulta zona e registros sem criar DNS, exige CONFIRMAR e grava exclusivamente arquivos root 0600. Recusa sobrescrever credenciais. Testes portateis de consulta e recusa adicionados. Solicitada autorizacao explicita do subdominio descartavel para homologacao; token real ainda pendente. Sem alteracao de DNS. Proximo: CI, deploy agrupado, configuracao assistida segura, teste real e demais modulos.

## Gancho generico de renovacao administrativa - build 000105

Certificado administrativo existente somente aceito com SAN unico, linhagem e webroot de renovacao exatos; gancho root exclusivo ignora linhagens alheias, evita reentrar na trava em emissao, confere journal, inventario, certificado e fingerprint apos reload. CI POSIX pendente, sintaxe local aprovada. Ativacao generica ainda exige configuracao inicial root e integracao menu; QA usa gancho especifico ja validado, preservado. Nao executar nova emissao para QA existente. Proximo: CI, integracao instalador/documentacao, status SSL, Python e demais modulos.

## Adaptador administrativo root - build 000104

CLI protegida plan/activate, configuracao root 0600, IPs aprovados e DNS independente, inventario de sites/nomes/portas Nginx, recusa de destino ocupado, desafio HTTP-01 e Certbot restrito a hostname, cadeia e fingerprint, probe HTTPS com ACL, transacao reversivel. Ativacao exige confirmacao root e nao adota configuracao externa. Sintaxe Windows validada; homologacao Linux, gancho generico de renovacao e integracao menu ainda pendentes. Nenhuma alteracao remota.

## Transacao administrativa isolada - build 000103

Biblioteca journalled para ativar primeiro HTTP-01 e depois proxy HTTPS exclusivo, com verificacao de certificado existente antes de qualquer emissao, idempotencia, recusa de destino sem registro e rollback apenas dos arquivos criados e conferidos. Certificado e configuracoes alheias preservados. Cinco testes POSIX preparam verificacao de ativacao, idempotencia, recusa, rollback e alteracoes externas; Windows apenas verifica sintaxe. CI pendente. Proxima etapa: adaptador root de inventario, Certbot, preflight e gancho, separacao da configuracao generica e QA existente. Nenhuma alteracao remota.

## Plano administrativo com DNS e inventario - build 000102

Builds 000100/101: quatro suites CI PR aprovadas. Mantenedor confirmou acesso QA em 29/12. Build 000102 prepara plano inerte para configuracao administrativa: DNS A/AAAA deve coincidir exatamente com IPs aprovados, hostname e porta exclusivos, webroot dedicado, familias IPv4/IPv6, ACL ou modo publico explicito, rejeicao da 443 opcional. Sem alteracoes remotas. Dez testes de politica e renderizacao local aprovados; CI pendente; falta adaptador root, transacao, gancho generico e instalador. Continuar demais modulos.

## Entrada amigavel do painel - build 000101

Navegador externo autenticado confirmou build 000099 na porta 8443 apos separacao definitiva: dashboard, cinco abas e formulario Ativar SSL com confirmacao e TOTP. Entrada raiz retornava 404, embora /login e /admin funcionassem. Build 000101 acrescenta redirecionamento relativo somente na raiz administrativa para /login, preservando porta e regras de acesso dos demais caminhos. Seis testes locais aprovados; redirecionamento instalado na QA com backup, Nginx -t e 302 relativo /login verificados, site hospedado preservado. CI pendente. Continuar integracao generica ao instalador, status SSL e demais modulos.

## Porta administrativa e renovacao - build 000100

Build 000099: quatro suites PR e base push aprovadas, pacote CI 18151648112 instalado na VPS QA com backup verificado, agente preservado. Fila real de SSL retornou done, journal ativo, certificado existente mantido e gancho root 0755 validado. Painel 8443 e site PHP/SQLite preservados. Usuario avisado. Certificado administrativo migrado de standalone para webroot exclusivo mediante certbot reconfigure (staging), backup e prova HTTPS, sem reemissao do certificado ativo. Build 000100 adiciona renderizacao inerte de desafio HTTP-01 exclusivo e rejeicao opcional do hostname administrativo em 443 (sem proxy), testes de caminho e isolamento. Gancho administrativo QA restrito a linhagem confirmou a renovacao a seco, recarga e fingerprint HTTPS; timer ativo. Modelo canonico com desafio HTTP-01, proxy 8443 e rejeicao do hostname administrativo na 443 instalado e validado localmente: TLS desconhecido e antigo recusados, login 8443 e site 443 aprovados. Backup e hashes privados. Integracao geral ao instalador, gancho generico e browser externo ainda pendentes. Cloudflare token nao configurado. Continuar modulos restantes.

## Validacao real de renovacao e sandbox de hospedagem - build 000099

A build 000098 passou nas quatro suites PR e tres suites push publicadas; artefato base push 18151321182 conferido e implantado na QA em 29/12/2026, backup privado verificado. Painel 8443, agente, site HTTPS real e dados anteriores preservados. Adocao TLS via CLI root passou e instalou o gancho; certbot renew --cert-name do site QA --dry-run --run-deploy-hooks passou, gancho retornou renewed e timer ativo. Duas tentativas pelo worker original foram recusadas com review. Diagnostico de unidade transitoria equivalente mostrou PHP-FPM -t requer /var/log/php8.4-fpm.log e Nginx -t requer /run/nginx.pid, logs e CAP_NET_BIND_SERVICE. Aplicando somente os quatro arquivos exatos e capacidade de bind no bounding set (nao ambiente), os testes de sintaxe e adocao idempotente passaram na mesma sandbox; nenhuma unidade instalada alterada. Build 000099 integra essa correcao e testes de politica de update/rollback. Aguardar CI e implantar; repetir fila TLS real. Certificado administrativo qa ainda usa standalone e precisa migracao webroot antes de remover 443. Cloudflare token real nao configurado, sem chamada API real. Proximo: porta administrativa e restante do roadmap.

## Gancho de renovacao Certbot · build 000098

Build 000098: apos ativar/adotar SSL, instala exclusivamente gancho Certbot root de deploy; ignora linhagens externas, evita reentrar na trava na emissao inicial, confirma inventario, journal, configuracao canonica, cadeia e fingerprint antes/depois do reload Nginx. Gancho divergente recusado. Documentacao HOSTING_SSL e dois testes POSIX adicionados; sintaxe aprovada localmente, CI pendente. CI da 000095 aprovado nas quatro suites PR; 000096/97/98 a conferir. Proximo: CI verde, implantar pacote agrupado na QA preservando site real e porta 8443, adotar TLS via fila/worker, testar renovacao a seco e registrar status. Depois demais modulos do roadmap. Nenhuma alteracao remota nesta build.

## SSL administrativo e sandbox · build 000097

Build 000097: acao Ativar SSL (HTTPS) habilitada para site publico ativo, confirmacao e TOTP pelo fluxo protegido, comando fixo por slug. Estado Publicado nao afirma SSL sem evidencia. PHP sites-only e nove testes portateis de protocolo aprovados. Worker recebe apenas os caminhos de estado ACME/Certbot necessarios; instalador prepara webroot root 0755, inclusive respeitando umask restritiva. Atualizacao e rollback de unidade limitados a acrescentar os tres caminhos exatos ao worker de hospedagem, demais restricoes preservadas. Sintaxe local aprovada, CI Debian pendente. Falta validar unidade e adocao TLS na VPS, gancho de renovacao, status SSL e restante dos modulos. Nenhum certificado ou configuracao remota alterados.

## Transacao e adaptador TLS root · build 000096

Build 000096: transacao TLS separa diario HTTP original de diario TLS, trava, backup, preparacao do desafio, emissao controlada, verificacao de cadeia e rollback. Adota HTTPS preexistente somente se modelo e diario canonicos, certificado valido e probe HTTPS/PHP correto; nunca reemite automaticamente estado anterior inconclusivo. Adaptador Debian confere inventario ativo, conta, pool, DNS, linhagem Certbot root, geracao unica, fullchain, nomes SAN exatos, fingerprint servido e probe sob UID do site. Sintaxe local e tres testes de modelo aprovados; cinco testes POSIX de transacao aguardam CI Debian. Incluido no staging; fila web, renovacao com gancho protegido e homologacao real do adaptador pendentes. Nenhuma alteracao na VPS nesta build; site HTTPS real preservado.

## Hospedagem real HTTPS homologada · build 000095

Em 29/12/2026 o mantenedor apontou teste.cdns.dev.br para a VPS QA e confirmou. Verificados DNS A aprovado, conta isolada nova teste-cdns-dev-br e inventario; backup SQLite conferido antes do cadastro. Site ficticio PHP le um banco SQLite privado, publicado pela CLI protegida da build 000090. HTTP local aprovado; Certbot webroot em diretorio root, staging e emissao real Let's Encrypt aprovados. Primeira verificacao do desafio retornou 403 imediatamente apos reload; rollback HTTP verificado, segunda com espera dos workers passou. Certificado valido ate 29/03/2027; vhost HTTPS instalado com cadeia completa, PHP/SQLite, navegador cloud e painel 8443 validados. O timer Certbot esta ativo, mas executar teste de renovacao e instalar gancho de reload protegido ainda pendentes. Nenhuma alteracao DNS feita pelo painel; Cloudflare token real ausente. Nenhuma mudanca em cdns.dev.br ou outros sites. O vhost HTTPS de teste foi manualmente instalado a partir da configuracao gerada; journal HTTP original foi preservado, futura transacao deve reconhecer o estado HTTPS exato antes de adotar. Backup privado e hashes em relatorio local. Build 000094: quatro suites PR e push aprovadas; VPS ainda 000090. Build 000095: gerador inerte HTTPS preserva aliases, listeners de familias aprovadas, protecao de dotfiles e PHP isolado, desafio webroot root-owned e fullchain. Tres testes portateis aprovados, hash do modelo exato coincide com o vhost validado na VPS. Falta integrar transacao, renovacao, worker e painel; CI 000095 pendente. Continue em entregas incrementais, preservando site real de QA.

## Fila painel Cloudflare · build 000094

Build 000094: nova acao Configurar DNS na Cloudflare na interface de hospedagem para conta publica reservada, com confirmacao, TOTP e sessao administrativas ja exigidas, protocolo fixo por slug e worker que invoca somente CLI root de criacao segura. PHP inventario/abas e nove testes de protocolo portateis passaram; testes POSIX do worker dependem do CI Debian (fcntl indisponivel no Windows). CI das builds 000091 e 000092 aprovado nas quatro suites PR; 000093 e 000094 a verificar. Nenhum token real configurado e nenhum DNS alterado. Implantacao QA agrupada apos CI completo, SSL e etapa de publicacao seguinte.

## Adaptador Cloudflare administrativo · build 000093

Build 000093: CLI root de consulta e criacao explicita para site publico reservado, conta conferida e nomes autorizados individualmente em arquivo root 0600 da zona. Token separado root 0600, sem argv ou PHP. Todos os nomes passam por preflight antes de criar; recusa conflitos; revalida resultado. Dez testes portateis Cloudflare aprovados, incluindo cinco novos do adaptador. Incluidos cliente, adaptador e gerador de proxy no staging de instalacao e manutencao. CI pendente. A consulta inicial de teste.cdns.dev.br nao encontrou A/AAAA; solicitado ao mantenedor criar A DNS-only no IP QA, sem alterar outros registros. Nao houve chamada Cloudflare real nem alteracao DNS pela CLI. Proximo: integracao fila e painel, SSL por dominio, publicacao real; demais modulos em seguida.

## Porta administrativa separada · build 000092

Em 29/12/2026 o mantenedor solicitou porta administrativa separada, pois cdns.dev.br sera o site principal. QA: 8443 HTTPS habilitada no proxy Nginx com backup privado e verificacao de sintaxe, reload, login HTTPS 200 com certificado valido nas duas portas. Navegador cloud autenticado confirmou dashboard e links na 8443 (build 000090). A 443 permanece temporariamente para continuidade; retirar somente apos migrar e validar o acesso administrativo. Nenhuma mudanca DNS nem producao. O painel interno continua exclusivo no loopback 18443. Build 000092 acrescenta gerador inerte de proxy administrativo com porta configuravel permitida pela Cloudflare, hostname exclusivo, TLS verificado, ACL por IP por padrao ou publico explicitamente, rejeicao de SNI/Host desconhecido. Quatro testes locais aprovados. Integracao ao instalador, protecao de firewall e renovacao do certificado do painel ainda pendentes. Consulte docs/installation/PANEL_PUBLIC_PROXY.md. Retomar integracao DNS/SSL de hospedagem e demais modulos conforme roadmap.

## Etapa 1 retomada · build 000091

Build 000091: cliente Cloudflare limitado a zona ativa explicitamente aprovada, registros A/AAAA DNS-only e enderecos publicos do inventario independente. Consulta completa e recusa de conflitos; cria somente ausentes com confirmacao, nunca sobrescreve ou exclui. HTTPS fixo sem redirecionamento, segredos nao retornados. Cinco testes sinteticos aprovados no Windows. Nenhuma chamada externa Cloudflare ou alteracao remota. Falta adaptador privilegiado, credencial restrita, fila/painel, teste real DNS e integracao ACME. Proxima entrega: integrar publicacao e SSL com seguranca e rollback; depois demais modulos do ROADMAP, sem formatar VPS nem modificar DNS de producao.

## Etapa 1 retomada para entrega agrupada · 0.4.0-alpha.1 · build 000090

Em 29/12/2026 às 09:02 (America/Sao_Paulo), a build 000088 do commit 43acfb2297c2cb5654ec488a1dd9c8366f3e7c7f foi implantada na VPS QA autorizada, a partir do artefato CI do push [52515619146](https://github.com/uilian-caetano/vps-control/actions/runs/52515619146), com SHA-256 conferido. As quatro suítes PR passaram; o ensaio de transição da árvore exata 000074 e rollback usou callbacks simulados, e o ensaio real Nginx/PHP-FPM/SQLite entre aliases passou em Debian descartável. Antes da implantação, backup do SQLite e das configurações/código/agente foi verificado por extração em diretório privado. Após atualização, HTTPS loopback, socket do agente, timer/worker de hospedagem, Nginx, PHP-FPM isolado, SQLite íntegro e chave MFA preservada foram confirmados; zero serviços com falha, 673 MiB de RAM disponíveis, swap zero. Acesso HTTPS público mantém restrição de IP preexistente. DNS e produção não foram alterados. Aviso enviado ao mantenedor para validar login/TOTP, reserva e ativação HTTP de domínio que já aponte para a QA. A ativação real de site público e TLS automático não estão homologados; entrega alpha, não release estável. Evidências sensíveis da recuperação ficam em .local/reports.

Em 29/12/2026 às 10:10 (America/Sao_Paulo), a build 000090 foi implantada na VPS QA autorizada, commit 3b51fc53d18aa0db1110bfd7a80b94661f0aec99, artefato da suíte base push [52526833412](https://github.com/uilian-caetano/vps-control/actions/runs/52526833412) e quatro suítes PR aprovadas. A primeira execução push falhou por resposta 503 em teste concorrente de login preexistente; reexecução e PR aprovadas, sem relaxar autenticação. Backup atual conferido, código e unidades preservados, SQLite íntegro e zero unidades com falha. Navegador autenticado confirmou cadastro simples de subdomínio fictício sem informar nome interno, geração automática e rascunho; cinco abas renderizadas e listagens reais de arquivos/bancos concluídas. O teste de hospedagem 000089 confirmou reserva, CRUD de arquivos e SQLite, backup/restauração e isolamento. DNS e produção permanecem intactos; ativação pública com domínio realmente apontado e SSL automático ainda não homologados. QA sem restrição por IP por decisão do mantenedor, senha/TOTP mantidos.

Build 000090: cadastro simplificado de domínio/subdomínio com nome interno automático, opções avançadas opcionais e abas Sites, Domínios, Arquivos, Bancos de dados e Python. Formulários de arquivos/SQLite mostram só os campos da operação. Build 000089 implantada e CI aprovado: reserva real, arquivos (criação/leitura/substituição/mover/permissões/remover), SQLite (criar/listar/tabelas/registros/cópia/restauração), UID dedicado e recusa de caminho inseguro confirmados no site fictício; PHP/SQLite/alias em Nginx temporário na VPS também passaram. DNS não alterado. Teste local PHP 8.4 de cadastro, abas e formulários passou; CI completo pendente.

Build 000089: teste real da build 000088 confirmou login, dashboard, cadastro e alias. Reserva pelo agente resultou em revisão após criar conta isolada, porque o sandbox systemd do Debian remove CAP_SETUID do conjunto efetivo apesar de já estar no limite permitido. Unidade transitória com AmbientCapabilities=CAP_SETUID, NoNewPrivileges e os demais limites preservados confirmou UID/GID do painel e capacidades efetivas/permissivas/ambientais zeradas no filho, com transação SQLite revertida. Correção limitada às unidades de hospedagem e dados, com backup/rollback de unidade gerenciada; CI e reteste pendentes.

Build 000088: ajuste da fixture CI 000074 para aplicar a mesma política de permissões do pacote real. Build 000087: três suítes PR passaram, incluindo o contador SQLite em Nginx/PHP-FPM; suíte base recusou diretório histórico com escrita de grupo. VPS sem alterações.

Build 000087: ensaio CI da árvore exata 000074 para candidato e rollback com dados sintéticos e callbacks de serviço simulados; teste real Nginx/PHP-FPM temporário com SQLite persistente entre aliases. CI das builds 000085/86 aprovado nas quatro suítes PR. Nenhuma alteração na VPS. CI do candidato pendente.

Build 000086: preparação root de PHP-FPM global com verificação do pool original Debian, backup privado, pool ocioso de socket root, IP aprovado e margem mínima de RAM. Restauração do estado mascarado somente sem pools de sites; capacidade reavaliada na ativação. Três testes portáteis de política passaram; três ensaios da transação em diretório descartável e CI pendentes. CI das builds 000082–000084 aprovado nas quatro suítes PR; build 000085 aguarda suíte base. Sem alteração na VPS.

Build 000085: atualização isolada do código do agente gerenciado, com backup privado, verificação de identidade/digest, socket e journal de interrupção; restauração explícita ou automática em falha. A VPS QA confirmou por leitura build 000074, manifesto íntegro do agente, Nginx ativo, PHP-FPM padrão mascarado e 691 MiB de RAM disponíveis. Nenhuma alteração remota. CI e ensaio do upgrade pendentes.

Build 000084: unidade/timer de hospedagem, integração na instalação limpa e atualização que adiciona o par ausente, preservando o conjunto anterior e revertendo em falha/rollback explícito. CI Debian e ensaio de atualização ainda pendentes; agente separado e ativação FPM ainda não integrados. Nenhuma mudança na VPS.

Build 000083: interface administrativa de reserva e ativação HTTP com TOTP, CSRF, Super Admin e resultado vinculado à sessão; testes de inventário ampliados e worker incluído no staging. Sintaxe PHP e as novas asserções de inventário/renderização chegaram ao teste legado de dashboard; este exige funções Linux/PHP 8.4 que não existem no PHP 8.0 do Windows. CI completo pendente. Instalação segura do worker e agente, FPM e homologação ainda pendentes. Sem alterações na VPS.

Build 000082: protocolo de fila de hospedagem dedicado, com reserva/ativação por slug e CLI fixa, estado privado e recusa de repetição de mutações interrompidas. CI das builds 000080 e 000081 aprovado nas quatro suítes PR; nenhuma alteração na VPS. Nove testes portáteis de protocolo aprovados; teste POSIX do executor pendente no CI. Falta integrar interface, unidade/timer, atualização do agente, ativação limitada de PHP-FPM e homologação.

Build 000081: adaptador de ativação HTTP Debian para inventário reservado, com IPs aprovados por root, revalidação DNS, checagem de conflitos Nginx/PHP-FPM, probe temporário sob UID de site e transição SQLite sob UID do painel. Três testes de conflitos locais aprovados, testes POSIX do adaptador e pacote pendentes no CI. Limite inicial: até dez domínios por site. A CLI exige Nginx e PHP-FPM globais ativos, não desmascara unidades, não altera DNS ou SSL. Falta fila web de Super Admin, instalação segura da unidade de worker em QA existente, ativação controlada de FPM e validação integrada. Nenhuma alteração na VPS.

CI das builds 000078 e 000079: quatro suítes de PR aprovadas, incluindo o ensaio de contas e Nginx/PHP no Debian.

Build 000080: biblioteca de ativação HTTP protegida com trava, diário, criação exclusiva de arquivos, verificação de sintaxe, recarga e probe por hooks, transição de inventário e rollback automático. Sintaxe aprovada, testes POSIX pendentes no CI. Próximo: adaptador Debian com inventário reservado, aprovação IP, verificação de conflitos e fila web. Nenhuma alteração na VPS.

Build 000079: plano público HTTP para nomes exatos e aliases com IPs independentes aprovados, verificando DNS e colisões de inventário. Mantém PHP-FPM dedicado, bloqueia arquivos ocultos antes do PHP e gera candidatos inertes. Três testes locais aprovados; ensaio Nginx/PHP real em Debian descartável pendente no CI. Próximo: transação de ativação, validação de conflitos e integração com fila administrativa. Sem mudança na VPS.

Build 000078: reserva administrativa de rascunhos locais ou públicos com validação de domínios e aliases, conta dedicada, associação transacional e retomada verificada. Testes de regressão e ensaio real no Debian descartável adicionados ao CI; resultado pendente. Próxima atividade: configuração genérica Nginx/PHP-FPM e integração com fila administrativa. A VPS de QA permanece na build 000074 por decisão do mantenedor; nenhuma modificação remota nesta entrega.

CI da build 000077: quatro suítes aprovadas.

Build 000077: corrige incompatibilidade dos ensaios de carga com a fronteira administrativa de 000076. As contas sintéticas adicionais autenticadas devem receber HTTP 403 nas rotas administrativas; o ensaio do dashboard usa duas sessões independentes do administrador único em banco descartável. O teste de login real com MFA do administrador continua no smoke de autenticação. Nenhuma permissão de produção foi ampliada. CI 000077 pendente. Publicação de sites, RBAC de hospedagem e atualização web assinada ainda pendentes.

Build 000076: fronteira administrativa provisória com recusa de identidades adicionais em todas as rotas administrativas autenticadas e TOTP para ativação Python; política de Super Admin e hospedagem documentada. Teste de unidade da fronteira adicionado. Contas de clientes, autorização por site e executor de atualização assinada continuam pendentes; não habilitar usuários adicionais. Build 000075: quatro suítes CI aprovadas. CI 000076 pendente.

Build 000075: navegação lateral responsiva, atalhos de hospedagem, cadastro de domínios públicos e subdomínios em rascunho, aliases de rascunho com validação e inventário. PHP 8.4 inclui HTML/CSS/JS. Estado público ainda não provisiona Nginx, contas, SSL ou DNS. Central de atualizações informa limitação real do executor; atualização pelo navegador não implementada. Corrigida fixture CI da build 000074 (auth_style.php ausente no ambiente de teste). QA da 000074 atualizou e mostrou dashboard escuro conforme mantenedor. CI 000075 pendente.

Build 000074: identidade visual responsiva de login, MFA e recuperação, tema automático por preferência do navegador, navegação direta para componentes e segurança, versão/build no painel. Homologação QA da 000073 informada pelo mantenedor: atualização, login HTTPS por domínio com restrição IP, dashboard e Google Authenticator TOTP funcionaram. Medição observada em repouso: 285/963 MiB, CPU 1,5%, swap zero. Quatro suítes CI aprovadas na 000073. CI 000074 pendente. Atualização assinada pelo navegador, IP real confiável, renovação SSL e módulos restantes ainda pendentes. Não inclui mudanças de proxy nem dados privados.

Build 000073: corrigida a validação da credencial de backup entregue por LoadCredential do systemd. O rastreamento QA apontou a verificação de proprietário/modo da chave temporária; systemd pode manter root como proprietário e conceder leitura ao UID do serviço por ACL. A exceção fica limitada ao caminho e ambiente da unidade dedicada, sem liberar permissões das chaves comuns nem alterar a chave original. Teste de regressão com ACL em contêiner CI. Instalação 000072 já possui manifesto, administrador e esquema; usar atualização de código a partir do pacote 000073, não novo setup. CI e recuperação real pendentes.

Build 000072: correção da instalação QA observada em Debian 13. A preparação da base permite exclusivamente a atualização necessária de libsqlite3-0 junto ao cliente sqlite3 da mesma versão, sem downgrade, com simulação, confirmação e versões fixadas. Outros upgrades e remoções permanecem bloqueados; componentes opcionais mantêm a política estrita. Teste de regressão adicionado. Build 000071 teve quatro suítes CI aprovadas, mas a instalação real parou antes da preparação do agente. CI 000072 e nova tentativa em QA pendentes.

Build 000071: entrada install-from-git.sh para diagnóstico sem mudanças e instalação interativa em Debian 13 limpo. Usa o pacote criado de HEAD com Composer, scripts/plugins desativados, checksum e REVISION. Recusa instalações anteriores, exige snapshot e confirmação antes do APT. Guia INSTALL_GIT.md. As quatro suítes do build 000070 passaram; novos testes e validação com systemd real pendentes. Não altera escopo dos módulos.

Decisão do mantenedor em 28/12/2026: encerrar a preparação desta entrega experimental e realizar a homologação dos recursos implementados na VPS de testes. O escopo integral do prompt mestre não está concluído. Não confundir funcionalidades ausentes com testes pendentes. A Etapa 2 será instalação controlada e validação em QA, sem autorizar neste registro alteração do servidor, DNS ou produção compartilhada. Ver [guia de teste QA](docs/installation/QA_TRIAL.md).

Build 000070: central prepara pacotes opcionais Python, MariaDB, Redis e Certbot com catálogo fixo, análise de capacidade, confirmação TOTP, fila, bloqueio de unidades novas e registro de falhas. Ativação/configuração não incluídas. Adicionados --qa-status, --setup e publicação do pacote via artefato de CI. As quatro suítes do build 000069 passaram; CI do 000070 pendente neste registro. Limites e pendências listados no guia QA.

## Histórico de desenvolvimento (até build 000069)

Branch feature/lite-qa. Desenvolvimento integral autorizado em duas etapas conforme AGENTS.md. Um código para todos os perfis. Análise independente e sem alterações. Recomendação nunca autoriza execução. Cinco modos com análise atualizada, dependências e confirmação para mudanças. Etapa 2 e qualquer alteração real aguardam autorização.

Entregue análise PHP compartilhada entre CLI e dashboard. Nove cenários sintéticos e sintaxe do template passaram localmente. Estimativas ainda sem calibração. O PR passou nas quatro suítes em 3f42b5b. O menu 2 agora chama o instalador em Debian preparado com agente verificado e vendor, trava, confirmação e reanálise. PHP local passou inclusive com porta ocupada e queda de memória simuladas. Ativação real ainda não verificada. Modos 3 a 5 usam o plano compartilhado e preparam opcionais compatíveis. Próxima atividade da Etapa 1 é integrar operações da Central com auditoria e rollback. Restam módulos completos, testes Debian com boot e homologação do pacote. O CI monta o pacote do commit com Composer e testa os modelos extraídos. SHA-256 verifica integridade, sem assinatura de origem. A prévia que copiava apenas index.php não instala o painel atual. Não executar na VPS.

CI 000045 · Incluída Capacity.php nos pacotes do painel. Teste Nginx usa arquivos temporários. Testes de propriedade executados no container Debian privilegiado apenas quanto ao UID. No commit ff1b9d6 passaram agente, coletor e sites. Build 000046 aplica o orçamento agregado a cada seleção automática e apresenta motivos de exclusão. As quatro suítes do PR passaram em 9a3f578. O build 000047 integra Sites, métricas e saúde na instalação limpa do painel. Compilação Python aprovada. Partida pelo systemd real e homologação pendentes.

Em 5138a4e o CI identificou que o PHP-FPM sem privilégios não lia vendor/autoload.php. Build 000050 separa permissões de distribuição e de código. A suíte de autenticação usa o vendor extraído.

Build 000051 · CI 000050 aprovado nas quatro suítes. Menu 7 a 9 e update.sh operam no painel com manifesto criado em instalação nova. Atualização limitada ao mesmo esquema, reparo com pacote original e desinstalação com preservação do agente, configurações e dados. Seis testes POSIX com systemd simulado. Resta reinstalação e recuperação de interrupção abrupta. Não aplicar a instalações anteriores.

Build 000052 · Quatro suítes aprovadas em 77c64da. Reinstalação do painel preservado via --reinstall com validação de integridade e porta. Central simula expansão sem cobrar novamente a base. PHP local aprovado para duplicidade, seleção inválida, conflito e margem de expansão. A Central ainda não executa mudanças. Reinstalação testada com serviços simulados no fluxo Debian, sujeita ao resultado do CI.

Build 000053 · CI de 8426bb7 aprovado. --prepare simula APT e exige confirmação com snapshot antes de instalar pacotes base e agente. Máscaras persistentes apenas para novas unidades padrão do Nginx e PHP-FPM. Dois testes locais passaram, um específico do Linux fica no CI. Preparação real com systemd pendente. Pacote revisado com vendor continua obrigatório para o painel.

Build 000054 · Em 8a9d341 os testes POSIX passaram e o teste de montagem do pacote bloqueou BUILD com escrita de grupo. Empacotamento agora restringe a árvore completa e o CI confere permissões após extração.

Build 000055 · CI de 4ec0bbe aprovado nas quatro suítes. Modos 2 a 5 verificam pacote e plano antes do APT. Seleção opcional de Python, Certbot, Redis e MariaDB com unidades mascaradas. Ativação, recuperação de instalação parcial, MySQL e e-mail pendentes. Testes locais de seleção e política passaram. Instalação real ainda não homologada.

Build 000056 · CI do build 000055 aprovado. Inventário somente de leitura com parâmetros vazios, peer verificado e respostas correlacionadas. PHP indica estado indeterminado se o agente estiver ausente ou antigo. Quatro testes de protocolo e testes PHP locais passaram. Integração por socket no CI Linux. Agentes antigos precisam de atualização separada.

Build 000057 · Backup local CLI do SQLite do painel com Sodium, limite de 256 MiB, chave binária independente de 32 bytes e diretório 0700. Restaurar somente em novo .sqlite3, removendo sessões. Não inclui chave MFA ou arquivos de aplicações. Sintaxe PHP local passou. Teste funcional depende do CI Debian com Sodium. Retenção, agendamento e destino externo pendentes.

Build 000058 · CI do build 000057 aprovado, incluindo restauração, remoção de sessões e recusa de adulteração no Debian. Instalações novas geram chave separada de backup, unidade e timer diário. O serviço testa a restauração antes de reter sete arquivos. Serviço real com LoadCredential e boot pendente. Guardar chaves e cópias fora da máquina permanece necessário.

Build 000059 · CI de 3bf9b70 passou nas quatro suítes. --rollback valida a última cópia anterior e o manifesto atual antes de parar o painel. Instalações gerenciadas anteriores ao timer mantêm as unidades originais. Testes de corrupção, repetição e conflito no CI. Documentado o escopo da recuperação no README.

Build 000060 · CI 000059 aprovado nas quatro suítes. CLI site_files.py confere manifesto e abandona privilégios antes de listar, pesquisar e ler a árvore pública. Leitura até 1 MiB. Teste de caminhos local aprovado, quatro casos Linux e execução com UID real no CI. Escrita, arquivos compactados e integração web pendentes.

Build 000061 · Modelos Python com limites de CPU e memória, socket Unix e proxy local. Dois testes de validação locais passaram. Ensaio Debian com Gunicorn e Uvicorn verifica resposta sob UID dedicado. Implantação permanente e integração administrativa pendentes.

Build 000062 · Executor CLI para aplicação preparada com venv e ambiente privado. Confere manifesto e identidade, cria unidades e testa HTTP pelo socket. Três testes locais passaram, um teste POSIX segue no CI. Implantação permanente e integração de operações no painel ainda pendentes de teste e conclusão.

Build 000063 · Formulário Sites autenticado envia identificador ao agente. Worker systemd inicia apenas unidades iguais ao manifesto root já implantado. Pedidos limitados e resultados no journal. Cinco testes locais de protocolo passaram. Estado final ainda sem retorno no painel. Instalações antigas exigem integração das unidades e atualização do agente. Etapa 1 segue aberta.

Build 000064 · Teste Debian do executor confirma que arquivos alterados bloqueiam execução de systemctl. Teste local rejeita identificadores inválidos. Resultado completo da ativação continua no journal e requer homologação com systemd.

Build 000065 · Painel consulta estados da fila pelo agente com sessão e CSRF. O resultado registra sucesso ou falha do serviço. Estados antigos ou indisponíveis aparecem como resultado indisponível. Testes locais de protocolo e sintaxe passaram. Homologação systemd pendente.

Build 000066 · O pedido permanece na fila até o resultado ser gravado. Colisões no arquivo de resultado não interrompem o processamento dos demais pedidos. Compilação Python aprovada.

Build 000067 · Central de Componentes: preparação do runtime Python por pedido com TOTP, fila, worker root com pacote fixo, reavaliação de capacidade e plano APT. Não ativa aplicações. Falhas exigem revisão e snapshot; sem rollback integral de pacotes. Novas instalações incluem timer; antigas exigem atualização de unidades e agente. Testes adicionados; CI e systemd real pendentes. Etapa 1 permanece aberta.

Build 000068 · CLI de arquivos por UID: criação, escrita com SHA-256 para substituição, movimentação sem sobrescrita, remoção não recursiva, permissões restritas e extração ZIP em pasta nova. CLI SQLite por site: banco privado fora do public, criação, tabelas e paginação, backup consistente e restauração em nome novo. Testes adicionados; integração web, edição de tabelas, MariaDB/MySQL e validação real pendentes. Etapa 1 continua aberta.

Build 000069 · integração web em Sites: operações de arquivos e SQLite por fila delimitada, UID de site, resultados privados com prazo, CSRF, TOTP para alterações e vínculo do resultado à sessão. Limite web 2 KiB, CLI para volumes maiores e ZIP. Sem SQL arbitrário. Testes de contrato adicionados; novas unidades e agente exigem instalação ou atualização controlada; CI e systemd real pendentes. Etapa 1 continua aberta.

## Histórico anterior


| Campo | Situação |
| --- | --- |
| Versão | 0.4.0 em desenvolvimento |
| Build | 000043 (desenvolvimento) · leitura DNS corrigida para IPv4 mapeado; desafio QA pendente |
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

O build 000032 ensaiou um virtual host Nginx e um pool PHP-FPM temporários sob a conta DEV já provisionada. O teste usou porta, socket e arquivos em `/run`, conferiu a resposta HTTP e um arquivo criado sob o UID do site, e comparou o estado dos serviços permanentes antes e depois. O [CI Debian 13](https://github.com/uilian-caetano/vps-control/actions/runs/51575856144) passou. Na VM, o SHA-256 do pacote passou, o virtual host retornou HTTP 200 e o PHP executou sob UID dedicado. A saída confirmou preservação das configurações e dos serviços permanentes. Nenhuma configuração permanente foi ativada; a próxima atividade autorizada na Fase 04 é preparar a ativação controlada com backup e rollback.

O preflight somente de leitura da VM confirmou SQLite no esquema 5 íntegro, conta DEV ativa, rascunho `fase4a` ainda ausente, destinos de configuração e conteúdo livres, portas 8080/8444 sem listener e Nginx e PHP-FPM ativos. O build 000033 prepara a associação do rascunho sintético ao SQLite permanente com backup privado e estado `reserved`, seguida de ativação HTTP em loopback com testes de sintaxe, reload, verificação de resposta e rollback que preserva o conteúdo. O [CI Debian 13](https://github.com/uilian-caetano/vps-control/actions/runs/51579904779) passou. Na VM, a saída enviada confirma o SHA-256 do ativador, os testes de sintaxe de Nginx e PHP-FPM, quatro unidades ativas e `RESULTADO` da instalação HTTP. A associação anterior é inferida como bem-sucedida porque o ativador exige o estado `reserved`; sua saída específica não foi enviada. O build 000034 adicionou TLS local com CA privada, validação de cadeia e nome, rollback e reativação. O [CI Debian 13](https://github.com/uilian-caetano/vps-control/actions/runs/51581626111) passou. A VM confirmou o SHA-256, quatro unidades ativas e o resultado do instalador HTTPS com certificado validado.

Na conferência independente da VM, o inventário estava `active`, quatro serviços ativos, HTTPS retornou 200 com SAN `fase4a.test` e vencimento em 22/06/2027; a conta `fase4b` não conseguiu ler o arquivo de `fase4a`. A primeira consulta DNS `.test` excedeu o timeout de 3 s e interrompeu o bloco. O bloco corrigido terminou com `RESULTADO`, repetiu essas verificações e registrou `tempo esgotado` para `ahostsv4` e `ahostsv6`, sem alterar o resolvedor. O rollback e a reativação TLS passaram com SHA-256, serviços ativos e resultados esperados. A medição Lite registrou RAM estimada de 308,1 MiB em repouso e 315,1 MiB sob carga, CPU de 2,1% e 4,1%, swap 0 MiB, nenhum OOM novo e 24 respostas HTTPS 200 (mediana 19,8 ms, máximo 47,7 ms). O Boot ID continuou `f5f2ed80-40c3-40de-83f7-f3b79a691a31` após `logout` e nova conexão SSH. Isso não comprova reboot da VM; a persistência **permanece pendente**. O bloco de confirmação exige ID diferente antes de validar serviços, SQLite e HTTPS. DNS público e ACME continuam sem ambiente de homologação.

Na execução posterior de `04-24b-confirmar-reboot-site-dev.txt`, o Boot ID passou a `0637bd0a-1940-414a-8c86-da001b9213c0`, as quatro unidades estavam `active`, e o bloco terminou com `RESULTADO: Boot ID mudou; inventário e HTTPS local preservados após reboot real.` A persistência do site DEV após reboot está validada. Faltam o rollback completo do runtime HTTP na VM, a homologação de DNS público/ACME e os testes de falha restantes. Não iniciar a Fase 05.

No ensaio seguinte, a primeira tentativa de rollback TLS recusou o arquivo `/etc/nginx/sites-available/vps-site-fase4a.conf` por hash divergente, sem aplicar a mudança. Capturas posteriores mostram o rollback HTTP aprovado, seguido de reativação HTTP e TLS aprovadas, com quatro serviços ativos e HTTPS local verificado pelo ativador. Isso comprova a capacidade de remover e reativar o runtime HTTP, mas a sequência exata entre a recusa TLS e o rollback HTTP não está documentada. Foi preparado um bloco somente de leitura para conferir hash TLS final, inventário, serviços e resposta HTTPS antes de fechar o ciclo no registro.

A conferência final na VM confirmou SHA-256 `76f6a46078c4c1621431528232acb0e4ed904bd9e760a4f586103608763aec63` da configuração TLS, inventário `active` para `fase4a.test`, quatro serviços ativos e resposta HTTPS 200. O bloco terminou com `RESULTADO: runtime HTTP e TLS reativados; inventário, configuração e serviços íntegros.` A causa da recusa no primeiro rollback TLS continua sem evidência suficiente; o site está operacional. Fase 04 permanece aberta para falhas restantes e homologação pública futura.

O ensaio de falhas isoladas passou na VM: Nginx rejeitou diretiva inválida em arquivo temporário, TLS rejeitou nome incorreto e arquivos, inventário e serviços permanentes ficaram preservados. O build 000035 acrescenta política pura de pré-emissão pública: somente domínio não local, endereços globais e DNS A/AAAA completo e igual ao inventário aprovado. Quatro testes sintéticos locais e o [CI Debian 13](https://github.com/uilian-caetano/vps-control/actions/runs/51592715958) passaram. Na VM, o bloco offline terminou com seis testes aprovados e `RESULTADO: política de DNS público e emissão recusou entradas inseguras; VM preservada.` Não houve tentativa de emitir certificado público. Emissão ACME, renovação e DNS público seguem bloqueados pela ausência de domínio controlado e ambiente QA. A Fase 05 não foi autorizada.

O build 000036 prepara somente os dados inertes do desafio HTTP-01 e os argumentos do Certbot webroot após verificar novamente domínio, DNS e IPs públicos. Os testes locais e o [CI Debian 13](https://github.com/uilian-caetano/vps-control/actions/runs/51595971054) passaram, incluindo a sintaxe Nginx. Na VM, o bloco offline concluiu oito testes em 0,037 s e terminou com `RESULTADO: modelo HTTP-01 e argumentos Certbot validados em /run; nenhum serviço alterado.` Nenhuma configuração foi instalada ou porta pública aberta. O fluxo de emissão e renovação não foi homologado, pois ainda não há domínio controlado nem ambiente QA.

O build 000037 prepara a verificação de um certificado público antes de implantação: CA confiável, finalidade de servidor, nome, 30 dias de validade e chave privada correspondente. Os testes sintéticos usam somente arquivos descartáveis. O [CI Debian 13](https://github.com/uilian-caetano/vps-control/actions/runs/51598418850) passou. Na VM, o SHA-256 foi confirmado, os três testes passaram em 2,308 s e o bloco terminou com `RESULTADO: cadeia, nome, prazo e chave de certificados sintéticos validados; serviços preservados.` Nenhum certificado real foi emitido ou substituído; a Fase 04 segue aberta para implantação e homologação QA.

O build 000038 registra em código a sequência proposta para liberação e rollback de certificado público em QA: trava por site, conferência do inventário e backup, validação do certificado em staging antes da troca, teste de sintaxe, reload e verificação HTTPS. O modelo é inerte e rejeita site local. Dois testes locais passaram; execução em Debian 13 e instalador privilegiado continuam pendentes. Nenhuma operação ACME foi executada na VM DEV.

O build 000039 implementa a biblioteca de transação QA com trava por site, geração privada, backup de configuração, validação prévia e após cópia do certificado, troca atômica, callbacks de sintaxe/reload/prova HTTPS e restauração verificada em falha. Os testes descartáveis cobrem instalação, renovação, rollback explícito, recusa de configuração alterada, falha de sintaxe, falha HTTPS e backup adulterado. O [CI Debian 13 da Fase 04](https://github.com/uilian-caetano/vps-control/actions/runs/51628868016) passou no commit `fcb8855`; o Windows confirmou sintaxe Python e testes portáveis. O workflow legado da Fase 01 [continua falhando](https://github.com/uilian-caetano/vps-control/actions/runs/51628867884) no passo que executa a suíte ampla do instalador; a causa não foi apurada nesta atividade e deve ser tratada antes do encerramento da fase. O adaptador privilegiado de QA, emissão Certbot, timer de renovação e homologação pública seguem pendentes. Nenhuma configuração da VM foi alterada por este build.

Na VM Debian 13 DEV, o mantenedor executou `04-33-validar-transacao-qa-offline.txt`. A captura confirma SHA-256 do pacote, sete testes aprovados em 0,038 s e `RESULTADO: transação QA sintética validada em /run; VM e serviços preservados.` A validação cobre o modelo e a transação com callbacks simulados, sem instalar certificado público ou exercitar serviços reais. O adaptador QA e a homologação pública continuam pendentes.

O mantenedor disponibilizou uma VPS pública de QA e registrou um domínio próprio para esta fase. O preflight somente de leitura confirmou Debian 13, 2 vCPUs, cerca de 1 GiB de RAM, disco com espaço livre, NTP sincronizado e SSH ativo. Nginx, PHP-FPM 8.4 e Certbot estão ausentes; portas 80 e 443 não possuem listener. O nome temporário do provedor resolveu localmente para `127.0.1.1`, portanto a saída da VPS não comprova seu DNS público; consulta externa confirmou o apontamento ao IP exibido no painel. O subdomínio de QA ainda não resolve. Nenhuma configuração foi alterada. O domínio e o IP específicos ficam no inventário privado em `.local/inventory/qa-publica.md`. Próximo passo: preparar instalação base e proteção do acesso SSH com backup e recuperação verificável; emissão ACME aguarda DNS de QA e porta 80 externa.

Foi preparado o bloco privado `04-35-preinstalacao-base-qa.txt` para conferir a política efetiva de SSH, candidatos APT e simular a instalação de pacotes sem daemon. O [plano da Fase 04](docs/reports/PHASE_04_PLAN.md#preparação-da-vps-pública-de-qa) separa essa base da ativação de Nginx/PHP-FPM. A instalação de pacotes aguarda a saída dessa simulação, a confirmação do console de recuperação e um snapshot do provedor. Nenhum pacote foi instalado nesta atividade.

A captura do preflight APT mostra simulação concluída sem remoções. O mantenedor confirmou acesso ao console e enviou captura de um ponto de restauração com estado `Disponível`; a restauração ainda não foi exercitada. O build 000040 prepara o instalador QA apenas para CA, Git, Python, PHP CLI/SQLite e SQLite CLI. Ele recusa remoções, upgrades de serviços protegidos, portas web ocupadas e destino de backup anterior, registra estado privado antes do APT e verifica SSH e portas depois. Nginx, PHP-FPM, Certbot, firewall e DNS não são configurados por esse instalador. Três testes locais e o [CI Debian 13 da Fase 04](https://github.com/uilian-caetano/vps-control/actions/runs/51645672401) passaram; execução na VPS ainda aguarda evidência. O workflow legado da Fase 01 [continua falhando](https://github.com/uilian-caetano/vps-control/actions/runs/51645672391) e requer diagnóstico separado. Em caso de falha de pacote, o retorno integral é pelo ponto de restauração do provedor, não por remoção automática de dependências.

A primeira tentativa do bloco `04-36-instalar-base-qa.txt` terminou com a mensagem externa `FALHA: instalador interrompido`; a saída anterior, que contém a causa, ainda não foi enviada. O estado de pacotes, manifesto, SSH e serviços na VPS não pode ser inferido dessa linha. Não repetir a instalação nem restaurar o snapshot antes de conferir o diagnóstico de leitura em `.local/reports/04-37-diagnosticar-base-qa.txt`. A instalação base permanece pendente de evidência.

O mantenedor preferiu entregas futuras por Git. A [decisão 0015](docs/decisions/0015-qa-git-delivery.md) prepara checkout em staging, commit e hashes fixados e instalação/rollback verificáveis, sem `git pull` na aplicação ativa. O próximo passo imediato é diagnosticar a instalação base interrompida; ainda não há evidência de Git instalado ou de atualização pela rede na VPS.

A inspeção curta após a falha encontrou o diretório de backup privado criado, mas Git, PHP CLI/SQLite e SQLite CLI ausentes no `dpkg-query`; `ssh.service` segue `active`. Assim a tentativa avançou além da criação do backup, mas não concluiu a instalação dos pacotes. A mensagem específica do APT e o estado do manifesto ainda faltam; nenhum novo comando de instalação deve ser executado antes desse diagnóstico.

O `apt-get --download-only` baixou 4.379 kB de arquivos Debian e terminou sem instalar pacotes; o plano exibiu 21 instalações e nenhuma remoção. Em comando separado, o mantenedor instalou Git pelos repositórios Debian e confirmou `git version 2.47.3`. Isso não explica a falha inicial nem comprova a instalação de PHP CLI e SQLite CLI. O build 000041 prepara `resume` para conferir o manifesto anterior e o hash de SSH, simular novamente o APT e registrar a saída integral da tentativa em log privado antes de verificar os pacotes e serviços. Os cinco testes locais e o [CI Debian 13 da Fase 04](https://github.com/uilian-caetano/vps-control/actions/runs/51648682079) passaram. A execução na VPS e o checkout Git ainda dependem de evidência. O snapshot do provedor continua sendo o retorno integral de pacotes.

O mantenedor executou o bloco Git fixado do build 000041 na VPS. Os dois hashes SHA-256 passaram, o manifesto e o SSH foram conferidos, e a instalação terminou com os seis pacotes base instalados, SSH íntegro, portas 80/443 livres e nenhum serviço web ativado. A instalação da aplicação QA, Nginx e PHP-FPM ainda não ocorreu. A primeira falha do instalador não teve causa identificada; a retomada concluiu normalmente.

O bloco privado `04-39-instalar-painel-qa-git.txt` prepara o bootstrap do painel na VPS a partir de commit e hashes fixados, com Nginx e PHP-FPM padrão desabilitados, dependências Composer fixadas e painel dedicado em loopback. A execução ainda depende da saída do mantenedor. O ponto de restauração do provedor é o rollback integral de pacotes; emissão ACME e publicação DNS não fazem parte deste bloco.

A primeira execução parou porque a cópia root do checkout não incluiu `agent/src/server.py`. O bloco foi corrigido e a retomada privada `04-39b-retomar-painel-qa.txt` foi preparada sem repetir APT nem Composer. A instalação do painel QA continua pendente da saída dessa retomada.

A primeira retomada parou antes da cópia devido a um SHA-256 transcrito incompleto no TXT. O hash foi recalculado do commit e corrigido no bloco de retomada e no bloco original. Nenhum novo resultado de instalação foi recebido.

O mantenedor executou a retomada corrigida. A saída final confirma `1 timers listed`, `RESULTADO: painel HTTPS em loopback e timer ativos`, verificação `OK` do hash de `/etc/ssh/sshd_config` e `RESULTADO: painel QA em HTTPS no loopback, inventário migrado e SSH preservado`. A instalação do painel e a migração do inventário estão confirmadas na VPS pública. O acesso visual por túnel SSH, o DNS público, o site de QA e a emissão ACME ainda não foram comprovados nesta saída.

O DNS público de `qa.cdns.dev.br` passou a retornar o IPv4 aprovado da VPS no servidor autoritativo Cloudflare e nos resolvedores 1.1.1.1/8.8.8.8, sem AAAA observado. O build 000042 prepara um virtual host Nginx exclusivo para o desafio HTTP-01 em porta 80, com verificação do DNS, backup da configuração padrão, teste local e rollback. A instalação na VPS, a prova de acesso externo à porta 80, a emissão Certbot e o site PHP público ainda dependem de evidência.

A primeira execução do desafio QA conferiu os cinco hashes, mas parou em `DNS diverge do inventário de IP público` antes de criar o virtual host. O `getent ahostsv4` da VPS retornou o IPv4 aprovado; `ahostsv6` devolveu apenas `::ffff:` desse mesmo IPv4, sem registro AAAA real. O build 000043 exclui esses endereços IPv4 mapeados do resultado AAAA. O teste de regressão passa localmente; a retomada na VPS ainda depende de evidência.

### QA 000257 — prova isolada de restauração por site (30/12/2026)
Build 256 instalada automaticamente 12h40:36 BRT, journal 255→256 done; seis unidades essenciais/timers ativas, nenhuma falha, readiness not-prepared, painel/site HTTPS 200. Build 257 prepara materialização de arquivo autenticado para diretório candidato no mesmo filesystem, sob UID do site, promoção de metadados e troca atômica journaled com rollback e preservação de originais. Teste CI descartável usa unidade transitória com escrita exclusiva no site selecionado, prova do cgroup sem swap e arquivo sentinela de outro site somente leitura. Sem ligação ao despacho de produção ou restauração na interface nesta build; aprovação e homologação CI pendentes. Próximo: trabalhador real e recibos de aprovação, quiescência de site ativo, restauração final, firewall protegido, revisão instalador/interface e checklist de aceitação.

Build 257 recusada no CI Fase 04 (systemd): arquivo candidato pertencente ao UID de site não pode receber fchmod com CAP_CHOWN e sem CAP_FOWNER. O arquivo já foi autenticado e materializado na fronteira real; a troca não ocorreu. Build 258 corrige a ordem de metadados no inode privado: adoção temporária root, chmod e devolução ao UID/GID exatos; não amplia capacidades. QA permanece 256 até aprovação.

### QA 000259 — despacho e painel de restauração de site reservado (30/12/2026)
258 instalada automaticamente às 12h55:56 BRT, journal done 256→258 e artifact18254824226. Quatro serviços e dois timers ativos, sem unidades com falha; readiness not-prepared, site e painel HTTPS200. 258 passou sete CI e prova real descartável de materialização autenticada, troca/rollback e originais retidos; outro site somente leitura. 259 integra contrato root single-use, unidade transitória por site a partir do worker de backup, verificação após troca sob UID, inventário exato dos originais retidos, nova ação de restauração reservada com confirmação específica, snapshot e TOTP. Prova CI real descartável pendente; nenhuma restauração de usuário, nenhum preparo real.

259 recusada Fase04 real systemd (job163393736330) antes do despacho: fixture tentou chmod depois de entregar arquivo à conta agente, CAP_FOWNER não permitido. 260 corrige somente a ordem chmod/chown do arquivo sintético; nenhuma permissão do serviço ampliada. QA 258 preservada até aprovação CI.

### QA 000261 — backup de site PHP ativo, prova descartável (30/12/2026)
260 ativa às 13h26:16 BRT, journal 258→260 done; cinco CI aprovados e prova real de despacho/restauração reservada, proteção de originais e captura subsequente. Quatro serviços e dois timers ativos, zero falhas, readiness not-prepared, painel/site 200. 261 prepara adaptador de backup PHP ativo com manutenção temporária 503 preservando listeners e TLS, locks nativos Certbot vinculados a PID/inodes, unidade sem swap, captura sob UID/cifra independente, limpeza antes de retomar o serviço, recuperação exata sem repetir job. CI descartável instala nginx/php-fpm/certbot somente no container, usa site sintético, sem dados reais ou alteração de VPS. Interface/fila de backup ativo ainda não ligada; aguarda prova CI e recuperação de interrupção. Próxima etapa integrar confirmação explícita de pausa/TOTP/snapshot.

261 CI Fase04 real job163406924266 recusou manutenção após Nginx/FPM alteração por nome local http colidindo com import http.client. Plano e dispatcher nativo Certbot passaram. 262 corrige colisão e prova staging ainda ausente após falha de pausa, mantendo retomada única; teste HTTP dedicado. Nenhuma permissão ampliada. VPS permanece 260 até CI aprovado.

262 recusada Fase04 real job163408647594: resposta 503 ainda não comprovada logo após reload assíncrono, runtime anterior comprovadamente retomado e nenhuma captura. 263 adiciona janela limitada de convergência e cabeçalho exato por site, sem aceitar resposta genérica ou ampliar privilégios.

### QA 000264 — autenticação operacional simplificada (30/12/2026)
Solicitação expressa do mantenedor às 13h34 BRT: TOTP somente ao autenticar no painel; não repetir códigos nas operações. A sessão autenticada (com fator cadastrado), expiração, AdminBoundary, CSRF, HMAC por plano, verificações root, confirmação e snapshot quando exigido são preservados. Exclusão/retomada exige digitar domínio principal exato, sem checkbox ou novo TOTP. Substituição dos códigos de recuperação exige confirmação explícita na sessão autenticada. Testes cobrem login TOTP antirreplay, autorização de sessão válida/expirada/forjada, não consumo de TOTP na operação, domínio correto/incorreto e ausência de campos de código nas operações. CI obrigatório antes de instalar. 263 contém prova real de backup ativo PHP com manutenção 503 exata, retomada e ciphertext, sem rota ativa publicada; Fase04 job163410182318 aprovou. Esta build contém a alteração de autenticação e o runtime anterior, prioridade para simplificação solicitada.

264 Fase04 real Debian job163412814112 recusou assert legado que exigia campo TOTP no formulário. Comportamento novo é o solicitado; 265 atualiza apenas duas expectativas de formulário, mantendo confirmação de alteração e verificando ausência do código operacional.
