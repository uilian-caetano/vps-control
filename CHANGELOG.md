# Histórico de alterações

## 0.4.0-alpha.1 · build 000081

- Adaptador Debian root para ativar hospedagem HTTP reservada, com IPs públicos aprovados em arquivo do operador, DNS revalidado e conflito conservador Nginx/FPM.
- Probe PHP temporário executado sob UID do site e transição de inventário sob UID do painel.
- Pacote de atualização inclui adaptador e dependências. Fila web, ativação da base FPM quando mascarada e SSL permanecem pendentes.

## 0.4.0-alpha.1 · build 000080

- Transação de ativação HTTP: cria somente configurações ausentes, com diário privado, verificação de sintaxe e probes antes do commit de inventário.
- Rollback automático das configurações criadas e recusa de adulterção, colisão ou nova execução após interrupção.
- Biblioteca sem comandos de sistema; adaptador privilegiado e fila web ainda pendentes.

## 0.4.0-alpha.1 · build 000079

- Gera candidatos HTTP Nginx/PHP-FPM com nome principal e aliases, pool isolado e validação DNS individual contra IPs aprovados.
- Protege arquivos ocultos antes da rota PHP. Ensaio real de PHP, HTML, CSS e aliases somente no loopback descartável.
- Planejamento sem ativar serviços; integração web, transação Nginx e SSL continuam pendentes.

## 0.4.0-alpha.1 · build 000078

- Reserva de conta isolada a partir de rascunho local ou público validado, com domínios e aliases conferidos.
- Reutiliza conta verificada em retomada; recusa manifesto ausente em inventário reservado.
- CLI administrativa; publicação Nginx, DNS, SSL e integração web ainda pendentes.

## 0.4.0-alpha.1 · build 000077

- Ajusta ensaios de carga ao bloqueio de identidades administrativas adicionais sem relaxar a política de segurança.
- Mantém teste do dashboard com sessões independentes do administrador único em banco descartável.

## 0.4.0-alpha.1 · build 000076

- Reforça fronteira administrativa de instalação com administrador único e exige TOTP novo na ativação Python.
- Documenta separação Super Admin, hospedagem e consulta. RBAC multiusuário e atualização web permanecem pendentes.

## 0.4.0-alpha.1 · build 000075

- Navegação lateral responsiva e atalhos de hospedagem.
- Cadastro de domínios públicos e aliases em rascunho; PHP com arquivos HTML/CSS/JS no mesmo site.
- Área de atualizações com estado real de disponibilidade; execução pelo navegador ainda pendente.
- Corrige fixture de teste de autenticação da build anterior.

## 0.4.0-alpha.1 · build 000074

- Identidade visual responsiva para login, MFA e recuperação com CSS local e tema automático.
- Navegação direta para componentes e segurança, versão e build exibidas no painel.
- Registra homologação inicial da build anterior em VPS de teste.

## 0.4.0-alpha.1 · build 000073

- Corrige validação da chave de backup fornecida pelo systemd via ACL, mantendo a chave original privada e as regras estritas de arquivos comuns.
- Adiciona regressão da credencial root com ACL, backup e restauração sob UID dedicado.

## 0.4.0-alpha.1 · build 000072

- Corrige bloqueio da dependência libsqlite3-0 na preparação da base Debian 13. Permite somente upgrade necessário junto a sqlite3 da mesma versão, após confirmação; fixa versões aprovadas e mantém demais bloqueios.
- Adiciona teste de regressão com plano APT observado na homologação.

## 0.4.0-alpha.1 · build 000071

- Entrada de instalação via Git com diagnóstico inicial, ferramentas APT, empacotamento Composer e setup interativo em servidor limpo.
- Guia passo a passo, identificação de instalações anteriores e proteção contra sobrescrita.

## 0.4.0-alpha.1 · build 000070

- Preparação sob demanda dos pacotes Python, MariaDB, Redis e Certbot pelo painel, sem ativar serviços.
- Diagnóstico de instalações anteriores, setup interativo de máquina limpa e pacote de QA disponibilizado pelo CI após testes.
- Congelamento da entrega experimental para homologação na Etapa 2. Escopo integral ainda incompleto; consulte o guia QA.

## 0.4.0-alpha.1 · build 000069

- Integração web de arquivos e SQLite com fila, worker isolado, resultados privados temporários e TOTP para alterações.
- Limites de conteúdo e paginação; consulta e download vinculados à sessão. Homologação e atualização de instalações anteriores pendentes.

## 0.4.0-alpha.1 · build 000068

- Operações de arquivos isoladas com escrita, movimentação, remoção não recursiva, permissões restritas e extração ZIP limitada.
- CLI SQLite privada por site com criação, navegação paginada, backup e restauração em novo banco. Integração web e demais bancos pendentes.

## 0.4.0-alpha.1 · build 000067

- Central de Componentes: preparação assíncrona do runtime Python com TOTP, fila, orçamento de capacidade, pacote fixo e diagnóstico de recuperação.
- Worker dedicado e testes de protocolo, TOTP e plano APT. Ativação de aplicações e atualização de instalações anteriores ainda pendentes.

## 0.4.0-alpha.1 · build 000066

- O pedido permanece na fila até o resultado ser gravado. Colisões no arquivo de resultado não interrompem o processamento dos demais pedidos. Compilação Python aprovada.

## 0.4.0-alpha.1 · build 000065

- Painel consulta estados da fila pelo agente com sessão e CSRF. O resultado registra sucesso ou falha do serviço. Estados antigos ou indisponíveis aparecem como resultado indisponível. Testes locais de protocolo e sintaxe passaram. Homologação systemd pendente.

## 0.4.0-alpha.1 · build 000064

- Teste Debian do executor confirma que arquivos alterados bloqueiam execução de systemctl. Teste local rejeita identificadores inválidos. Resultado completo da ativação continua no journal e requer homologação com systemd.

## 0.4.0-alpha.1 · build 000063

- Formulário Sites autenticado envia identificador ao agente. Worker systemd inicia apenas unidades iguais ao manifesto root já implantado. Pedidos limitados e resultados no journal. Cinco testes locais de protocolo passaram. Estado final ainda sem retorno no painel. Instalações antigas exigem integração das unidades e atualização do agente. Etapa 1 segue aberta.

## 0.4.0-alpha.1 · build 000062

- Executor CLI para aplicação preparada com venv e ambiente privado. Confere manifesto e identidade, cria unidades e testa HTTP pelo socket. Três testes locais passaram, um teste POSIX segue no CI. Implantação permanente e integração de operações no painel ainda pendentes de teste e conclusão.

## 0.4.0-alpha.1 · build 000061

- Modelos Python com limites de CPU e memória, socket Unix e proxy local. Dois testes de validação locais passaram. Ensaio Debian com Gunicorn e Uvicorn verifica resposta sob UID dedicado. Implantação permanente e integração administrativa pendentes.

## 0.4.0-alpha.1 · build 000060

- CI 000059 aprovado nas quatro suítes. CLI site_files.py confere manifesto e abandona privilégios antes de listar, pesquisar e ler a árvore pública. Leitura até 1 MiB. Teste de caminhos local aprovado, quatro casos Linux e execução com UID real no CI. Escrita, arquivos compactados e integração web pendentes.

## 0.4.0-alpha.1 · build 000059

- CI de 3bf9b70 passou nas quatro suítes. --rollback valida a última cópia anterior e o manifesto atual antes de parar o painel. Instalações gerenciadas anteriores ao timer mantêm as unidades originais. Testes de corrupção, repetição e conflito no CI. Documentado o escopo da recuperação no README.

## 0.4.0-alpha.1 · build 000058

- CI do build 000057 aprovado, incluindo restauração, remoção de sessões e recusa de adulteração no Debian. Instalações novas geram chave separada de backup, unidade e timer diário. O serviço testa a restauração antes de reter sete arquivos. Serviço real com LoadCredential e boot pendente. Guardar chaves e cópias fora da máquina permanece necessário.

## 0.4.0-alpha.1 · build 000057

- Backup local CLI do SQLite do painel com Sodium, limite de 256 MiB, chave binária independente de 32 bytes e diretório 0700. Restaurar somente em novo .sqlite3, removendo sessões. Não inclui chave MFA ou arquivos de aplicações. Sintaxe PHP local passou. Teste funcional depende do CI Debian com Sodium. Retenção, agendamento e destino externo pendentes.

## 0.4.0-alpha.1 · build 000056

- CI do build 000055 aprovado. Inventário somente de leitura com parâmetros vazios, peer verificado e respostas correlacionadas. PHP indica estado indeterminado se o agente estiver ausente ou antigo. Quatro testes de protocolo e testes PHP locais passaram. Integração por socket no CI Linux. Agentes antigos precisam de atualização separada.

## 0.4.0-alpha.1 · build 000055

- CI de 4ec0bbe aprovado nas quatro suítes. Modos 2 a 5 verificam pacote e plano antes do APT. Seleção opcional de Python, Certbot, Redis e MariaDB com unidades mascaradas. Ativação, recuperação de instalação parcial, MySQL e e-mail pendentes. Testes locais de seleção e política passaram. Instalação real ainda não homologada.

## 0.4.0-alpha.1 · build 000054

- Em 8a9d341 os testes POSIX passaram e o teste de montagem do pacote bloqueou BUILD com escrita de grupo. Empacotamento agora restringe a árvore completa e o CI confere permissões após extração.

## 0.4.0-alpha.1 · build 000053

- CI de 8426bb7 aprovado. --prepare simula APT e exige confirmação com snapshot antes de instalar pacotes base e agente. Máscaras persistentes apenas para novas unidades padrão do Nginx e PHP-FPM. Dois testes locais passaram, um específico do Linux fica no CI. Preparação real com systemd pendente. Pacote revisado com vendor continua obrigatório para o painel.

## 0.4.0-alpha.1 · build 000052

- Quatro suítes aprovadas em 77c64da. Reinstalação do painel preservado via --reinstall com validação de integridade e porta. Central simula expansão sem cobrar novamente a base. PHP local aprovado para duplicidade, seleção inválida, conflito e margem de expansão. A Central ainda não executa mudanças. Reinstalação testada com serviços simulados no fluxo Debian, sujeita ao resultado do CI.

## 0.4.0-alpha.1 · build 000051

- CI 000050 aprovado nas quatro suítes. Menu 7 a 9 e update.sh operam no painel com manifesto criado em instalação nova. Atualização limitada ao mesmo esquema, reparo com pacote original e desinstalação com preservação do agente, configurações e dados. Seis testes POSIX com systemd simulado. Resta reinstalação e recuperação de interrupção abrupta. Não aplicar a instalações anteriores.

## 0.4.0-alpha.1 · build 000050

- Código e dependências legíveis pelo PHP-FPM dentro do pacote. Diretório de saída e arquivo compactado permanecem privados.

## 0.4.0-alpha.1 · build 000049

- Pacote Debian com revisão, agente, dependências Composer e SHA-256. CI testa modelos extraídos em ambiente descartável.

## 0.4.0-alpha.1 · build 000048

- Menu Essencial para Debian preparado, diagnóstico do painel atual e recusa de plano alterado ou bloqueado.

## 0.4.0-alpha.1 · build 000047

- Instalação limpa inclui migração 005, coletores e timers de métricas e saúde. O CI Debian também testa a capacidade.

## 0.4.0-alpha.1 · build 000046

- Simulações automática e completa respeitam o orçamento agregado e explicam exclusões. A personalizada mantém as escolhas e bloqueia excesso.

## 0.4.0-alpha.1 · build 000045

- Corrigidos o pacote do dashboard e o isolamento dos testes Nginx e de ativação.

## 0.4.0-alpha.1 · build 000044

- Integrados os históricos Lite e do painel autenticado. Análise de capacidade e simulação dos modos separadas da execução.

## 0.2.0-alpha.1 · build 000005

- Experimental clean Debian 13 installer, dedicated loopback Nginx/PHP-FPM, existing agent integration and read-only resource dashboard.
- SSH tunnel and local bcrypt HTTP authentication; no public deployment.
- Diagnostic command and static/CLI tests; real VPS validation and complete authentication remain pending.

## 0.4.0 em desenvolvimento · build 000043

- Corrigida a leitura DNS de `getent ahostsv6` para não contar endereços IPv4 mapeados (`::ffff:`) como registros AAAA publicados. A recusa anterior ocorreu antes de instalar o desafio HTTP-01.

## 0.4.0 em desenvolvimento · build 000042

- Preparado instalador QA para o virtual host restrito ao desafio HTTP-01 na porta 80. Confere DNS público e IP aprovado, preserva o painel em loopback, guarda o estado do site padrão Nginx, testa sintaxe e resposta local, e oferece rollback do próprio virtual host. Nenhum certificado é emitido neste build.

## 0.4.0 em desenvolvimento · build 000041

- Preparada retomada da instalação base de QA após manifesto existente: valida estado e hash de SSH, simula novamente o APT e grava saída integral em log root privado para diagnóstico. O download APT passou e o Git 2.47.3 foi instalado separadamente na VPS; PHP CLI e SQLite CLI ainda aguardam verificação.

## 0.4.0 em desenvolvimento · build 000040

- Preparado instalador restrito da base QA sem daemon, com simulação APT, recusa de remoções e alterações de serviços protegidos, backup privado de estado e verificação do SSH após instalar. Não altera Nginx, PHP-FPM, Certbot, DNS ou firewall. A execução depende de snapshot do provedor.

## 0.4.0 em desenvolvimento · build 000039

- Adicionada biblioteca de transação QA para instalação, renovação e rollback de certificados previamente preparados. Usa trava, gerações privadas, backup, validação antes de reload e restauração em falha. Testes descartáveis simulam serviços; não há comando público de implantação ou execução de Certbot.

## 0.4.0 em desenvolvimento · build 000038

- Preparado modelo inerte da sequência de implantação e rollback de certificado público em QA, com escopo por site, trava, backup, validação antes de reload e teste HTTPS posterior. Não executa Certbot nem altera serviços.

## 0.4.0 em desenvolvimento · build 000037

- Adicionada validação prévia de certificado público com OpenSSL: cadeia de confiança, finalidade de servidor, nome, validade mínima e correspondência entre certificado e chave privada. Testes usam certificados sintéticos descartáveis e incluem recusa de nome, prazo, chave e symlink inválidos. Nenhuma configuração ou certificado real foi alterado.

## 0.4.0 em desenvolvimento · build 000036

- Adicionado modelo inerte de virtual host HTTP-01 na porta 80 e vetor de argumentos Certbot webroot, construídos somente após validação de domínio, DNS e IPs públicos. Inclui recusas para domínio local, DNS divergente e contato inválido. Nenhuma emissão ou alteração de serviços foi feita.

## 0.4.0 em desenvolvimento · build 000035

- Adicionada política pura que exige domínio público validado e correspondência exata entre A/AAAA e inventário de IPs globais antes de qualquer futura emissão ACME. O ensaio de falhas isoladas passou na VM: Nginx e TLS recusaram entradas inválidas sem alterar arquivos, inventário ou serviços permanentes.

## 0.4.0 em desenvolvimento · build 000034

- Adicionado HTTPS local para `fase4a.test` em loopback, com CA e chave privadas, validação do nome e cadeia, backup da configuração HTTP, rollback e reativação. O runtime HTTP também pode ser reativado após rollback sem recriar o conteúdo do site.

## 0.4.0 em desenvolvimento · build 000033

- Preparada associação permanente do site DEV sintético ao inventário, com backup privado e reversão de estado sem apagar registros. Adicionado ativador HTTP em loopback para Nginx e PHP-FPM, com arquivos exclusivos, testes de sintaxe, reload verificado e rollback que preserva o conteúdo do site.

## 0.4.0 em desenvolvimento · build 000032

- Adicionado ensaio temporário de virtual host Nginx e pool PHP-FPM para a conta DEV já provisionada. O teste confere HTTP 200 e a propriedade de um arquivo criado pelo PHP sob o UID do site, sem instalar configuração permanente.

## 0.4.0 em desenvolvimento · build 000031

- Adicionada associação controlada entre rascunho do inventário e conta de site já provisionada: o comando root confere o manifesto e os diretórios sob trava, e a conta do painel altera apenas o estado do registro correspondente. Preparado ensaio com cópia temporária do SQLite.

## 0.4.0 em desenvolvimento · build 000030

- Corrigida a transcrição do SHA-256 do template observado na VM. O build anterior recusava o arquivo antes de alterá-lo; a checagem agora valida o comprimento e os caracteres do hash.

## 0.4.0 em desenvolvimento · build 000029

- Corrigido o instalador do menu para aceitar o hash observado do template na VM e aplicar apenas as três alterações de navegação ao arquivo instalado, preservando as demais diferenças. Backup e rollback continuam protegidos por hashes.

## 0.4.0 em desenvolvimento · build 000028

- Adicionado menu principal com links para Visão geral e Sites nas duas telas administrativas. A página de sites usa o cabeçalho do painel e explica que o rascunho não consulta DNS nem ativa o site. Preparado instalador DEV com hashes, backup privado e rollback.

## 0.4.0 em desenvolvimento · build 000027

- Corrigida a lista de rotas do Nginx do painel para incluir `/sites`, com backup verificado, teste de sintaxe e rollback da configuração DEV.

## 0.4.0 em desenvolvimento · build 000026

- Corrigido o ciclo de instalação do inventário para reiniciar o PHP-FPM após mudar código e esquema; adicionada reativação protegida a partir do backup existente após rollback.

## 0.4.0 em desenvolvimento · build 000025

- Adicionado inventário privado de sites e domínios com migração SQLite explícita, cadastro administrativo como rascunho, CSRF e teste de unicidade. O cadastro não ativa Nginx nem PHP-FPM.

## 0.4.0 em desenvolvimento · build 000024

- Provisionador DEV de UID/GID e diretórios por site, com manifesto privado, trava, verificação e rollback que preserva a identidade reservada; ensaio real limitado ao container descartável do CI.

## 0.4.0 em desenvolvimento · build 000023

- Preparada política de contas de serviço e permissões por site, com ensaio `systemd-sysusers --dry-run` que confere a preservação do banco de identidades da VM.

## 0.4.0 em desenvolvimento · build 000022

- Staging reversível de dois sites com manifesto de hashes, recusa de colisão, symlink e arquivo alterado; teste de sintaxe Nginx sem recarregar serviços.

## 0.4.0 em desenvolvimento · build 000021

- Adicionada consulta DNS limitada a domínios previamente validados, com prazo de três segundos e resultados A/AAAA apenas para leitura.

## 0.4.0 em desenvolvimento · build 000020

- Iniciada a Fase 04 com plano de aceite, decisão de isolamento e validação de identificadores, domínios e modelos locais de Nginx e PHP-FPM.

## 0.3.0 em desenvolvimento · build 000019

- Corrigida a reativação do timer após rollback: o estado `disabled` do systemd pode retornar código 1.

## 0.3.0 em desenvolvimento · build 000018

- Instalador e reversão do monitor local DEV com backup e verificação HTTPS.

## 0.3.0 em desenvolvimento · build 000017

- Verificações locais HTTP e HTTPS, vencimento TLS, histórico de sete dias e alertas com recuperação no dashboard.

## 0.3.0 em desenvolvimento · build 000016

- Ensaio Lite do dashboard com histórico sintético completo e verificação de persistência no Debian.

## 0.3.0 em desenvolvimento · build 000015

- Instalador DEV compatível com o formulário original e com a versão com QR local.

## 0.3.0 em desenvolvimento · build 000014

- Ativação do dashboard e timer DEV com backup e reversão operacional.

## 0.3.0 em desenvolvimento · build 000013

- QR Code local para cadastro TOTP com alternativa manual.

## 0.3.0 em desenvolvimento · build 000012

- Dashboard autenticado com gráficos, histórico, alertas locais e atualização sem renovação de sessão.

## 0.3.0 em desenvolvimento · build 000011

- Histórico SQLite privado com retenção de sete dias, modelos systemd e ensaio temporário de coleta por minuto.

## 0.3.0 em desenvolvimento · build 000010

- Coletor de métricas do Debian por CLI, com leitura de CPU, carga, RAM, swap, disco, inodes e tempo de atividade.
- Testes de leituras parciais, reinício, socket do agente e comparação com `/proc` e `df` sob conta sem root.

## 0.2.0 em desenvolvimento · build 000009

- Instalação do painel DEV com HTTPS em loopback, instâncias dedicadas e timer de retenção.
- Verificação da instalação e desativação reversível do painel e do timer, com dados preservados.

## 0.2.0 em desenvolvimento · build 000008

- Limites transacionais de autenticação por conta, IP e painel, com HTTP 429 e tempo de espera.
- Auditoria de autenticação, limites e sessões com origem pseudonimizada e migração dos eventos de MFA.
- Retenção de 30 dias por CLI e timer systemd preparado para ativação futura.

## 0.2.0 em desenvolvimento · build 000007

- Cadastro e desafio TOTP antes da criação da sessão administrativa.
- Códigos de recuperação de uso único, substituição com TOTP e recuperação administrativa por CLI com revogação.
- Migração de MFA com chave separada do SQLite, registro de eventos e ensaio isolado no Debian 13.

## 0.2.0 em desenvolvimento · build 000006

- Login HTTPS com verificação Argon2id e rehash quando aplicável.
- Sessões no SQLite com cookie seguro, rotação, expiração, logout e encerramento de outras sessões.
- Migração explícita de sessões e ensaio isolado de HTTPS em Debian 13.

## 0.2.0 em desenvolvimento · build 000005

- Base HTTP do painel em loopback, com pool PHP-FPM dedicado e raiz web restrita.
- Migração SQLite inicial e criação do primeiro administrador por CLI com senha sem eco e hash Argon2id.
- Testes de concorrência, restauração, proteção de banco existente e exposição de rotas.

## 0.1.0 em desenvolvimento · build 000004

- Instalação permanente do agente e habilitação do socket no boot.
- Rollback condicionado à identidade e ao conteúdo dos arquivos gerenciados.
- Verificação do socket e das contas definitivas com instalação, rollback e reinstalação no CI Linux.

## 0.1.0 em desenvolvimento · build 000003

- Operação `ping` do agente Python por socket Unix com validação das credenciais do cliente.
- Preparação da instalação em diretório novo, com verificação de colisões e manifesto SHA-256.
- Testes de protocolo, integração em Linux e preservação de configurações.

## 0.1.0 em desenvolvimento · build 000002

- Preflight Debian com inspeção, dry-run e códigos de saída documentados.
- Contrato inicial do agente local com autenticação do processo cliente e limites de mensagens e tempo.
- Inventário de desenvolvimento e validação SSH concluídos para encerrar a Fase 00.

## 0.0.1 · build 000001

- Estrutura inicial para aplicação, agente, instalador, configurações, banco, testes, documentação e distribuição.
- Roadmap, requisitos, regras de desenvolvimento e apresentação em português e inglês.
- Licença MIT confirmada pelo mantenedor e regras de exclusão para dados locais.
- Detalhes da entrega e pendências em [PROJECT_STATUS.md](PROJECT_STATUS.md).
