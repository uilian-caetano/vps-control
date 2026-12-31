# Fase 02 · Autenticação e segurança fundamental

**Versão em desenvolvimento** 0.2.0 · **Build atual** 000009

## Etapa 1 · Base e primeiro administrador · build 000005

O mantenedor aprovou o [plano de autenticação e segurança](../security/PHASE_02_PLAN.md). Nesta entrega, o site em loopback encaminha apenas `/healthz` ao pool PHP-FPM dedicado, com a identidade Unix `vps-control-panel`. A raiz web é `src/public`. As definições do site e do pool são modelos para ativação em ambiente isolado.

O utilitário CLI usa um terminal interativo para ler e confirmar a senha sem eco. O SQLite fica em um diretório privado. Um `BEGIN IMMEDIATE` serializa a migração, a inserção do primeiro administrador e o registro que fecha o bootstrap. A presença desse registro impede repetir a criação mesmo se a linha do administrador for removida.

A senha é armazenada com Argon2id. O custo de partida nesta entrega é 19 MiB, duas iterações e uma thread. O custo e a concorrência de login serão medidos no perfil Lite antes da abertura de uma rota de autenticação. [Armazenamento de senhas OWASP](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html) · [Transações SQLite](https://www.sqlite.org/lang_transaction.html)

## Verificações

Os testes de migração, concorrência entre dois processos, reabertura de uma cópia restaurada e preservação de banco existente passaram no Windows e no Debian 13 do CI. O ensaio em Debian 13 executou Nginx e PHP-FPM reais, obteve HTTP 200 na rota de saúde, confirmou o UID do pool dedicado e conferiu que POST e caminhos privados não ficaram expostos. Em um PTY descartável, criou uma conta de teste com senha sem eco, verificou o hash Argon2id e observou que uma segunda execução foi recusada. [GitHub Actions](https://github.com/uilian-caetano/vps-control/actions/runs/51142186974)

### Ensaio na VM Debian 13

O mantenedor executou o bloco no MobaXterm. A conferência SHA-256 dos arquivos de validação passou e Nginx e PHP-FPM aprovaram as configurações temporárias.

| Verificação | Resultado |
| --- | --- |
| Site e pool dedicado | Site em loopback, `GET /healthz` com HTTP 200 e worker PHP-FPM com o UID dedicado |
| Exposição web | POST recusado e caminhos administrativos e privados sem rota pública |
| Primeiro administrador | Senha lida e confirmada sem eco. Conta única criada em SQLite privado e hash Argon2id conferido. |
| Isolamento | Configurações e estado dos serviços existentes preservados, ambiente temporário removido |

O administrador criado pertenceu ao banco descartável do ensaio. Login HTTP, sessões, segundo fator, recuperação administrativa e ativação permanente pertencem às etapas seguintes. [Procedimento de validação](../installation/INSTALLATION.md#validar-a-base-do-painel-e-o-primeiro-administrador)

## Etapa 2 · Login e sessões · build 000006

O login valida a senha com Argon2id somente em HTTPS. A pré-sessão protege o formulário com CSRF e é substituída por uma sessão nova após login válido. A aplicação define cookie `Secure`, `HttpOnly` e `SameSite=Strict`. O servidor aplica 20 minutos de inatividade e duração absoluta de oito horas. Logout e encerramento de outras sessões revogam os registros correspondentes no SQLite.

A migração 002 é aplicada explicitamente e preserva o hash do administrador existente. Os testes verificaram rehash após autenticação, expiração por inatividade e por prazo absoluto, rotação, revogação e preservação da regra de bootstrap único.

O CI Debian 13 executou Nginx, PHP-FPM e o fluxo de login com um certificado TLS temporário conferido pelo cliente. Validou rejeição de senha e CSRF inválidos, proteção da área administrativa, atributos do cookie, rejeição do identificador anterior, logout e revogação de outra sessão. A regressão da Fase 01 passou. [CI da Fase 02](https://github.com/uilian-caetano/vps-control/actions/runs/51146495777) · [CI da Fase 01](https://github.com/uilian-caetano/vps-control/actions/runs/51146495644)

### Ensaio na VM Debian 13

O mantenedor executou o build 000006 pelo MobaXterm. A conferência SHA-256 passou e Nginx e PHP-FPM validaram as configurações temporárias. O site em loopback respondeu HTTP 200 na rota de saúde com o UID do pool dedicado.

| Verificação | Resultado |
| --- | --- |
| SQLite | Banco privado com administrador único e hash Argon2id conferido. O comando de migração concluiu com o esquema de sessões disponível. |
| HTTPS e sessão | Certificado temporário verificado pelo cliente de teste. Login válido abriu a área administrativa e substituiu o identificador da pré-sessão. O ensaio conferiu os atributos do cookie e a rejeição do identificador anterior. |
| Rejeições | A área administrativa exigiu autenticação. O login rejeitou senha incorreta e token CSRF inválido. O logout também rejeitou CSRF inválido. |
| Logout e revogação | A revogação encerrou a outra sessão e manteve a atual. O logout invalidou a sessão atual e instruiu o cliente a remover o cookie. |
| Isolamento | Configurações e serviços existentes preservados. Ambiente de teste, certificado e banco descartáveis removidos. |

A Etapa 2 está validada na VM no escopo do ensaio isolado. Os prazos de expiração foram verificados nos testes automatizados. Seguem pendentes a calibração do custo Argon2id sob concorrência e a ativação permanente do painel com TLS. TOTP, recuperação, limitação de tentativas e auditoria pertencem às etapas seguintes. [Procedimento de validação](../installation/INSTALLATION.md#validar-login-https-e-sessões) · [Decisão de arquitetura](../decisions/0007-http-auth-and-sessions.md)

## Etapa 3 · TOTP e recuperação administrativa · build 000007

O fluxo HTTPS exige confirmação do autenticador no cadastro e segundo fator antes de abrir a área administrativa. OTPHP verifica os códigos e o SQLite registra o passo aceito junto com a promoção da sessão. A chave Sodium fica em arquivo privado separado do banco. A migração preserva o administrador e invalida as sessões criadas pelo fluxo sem MFA. [Decisão sobre TOTP e recuperação](../decisions/0008-totp-and-admin-recovery.md)

O cadastro emite oito códigos de uso único. Um código válido revoga sessões e desafios anteriores. Um novo TOTP permite substituir os códigos ainda disponíveis. A recuperação administrativa por CLI redefine a senha, invalida as sessões e exige novo cadastro. Cadastro, uso e substituição de códigos e recuperação por CLI são registrados sem segredos.

Os três testes de integração PHP passaram no Windows com PHP 8.4. No CI Debian 13, Nginx e PHP-FPM validaram o cadastro, o acesso bloqueado antes do segundo fator, a rejeição concorrente de reutilização de TOTP, a recuperação de uso único, a recuperação por CLI, o novo cadastro e o logout. A regressão da Fase 01 passou. [CI da Fase 02](https://github.com/uilian-caetano/vps-control/actions/runs/51151256556) · [CI da Fase 01](https://github.com/uilian-caetano/vps-control/actions/runs/51151256722)

### Ensaio na VM Debian 13

O mantenedor executou pelo MobaXterm o ensaio da revisão `46f673b`. O SHA-256 do pacote foi confirmado e o relógio indicou `NTPSynchronized=yes`. Nginx e PHP-FPM aprovaram as configurações temporárias, e a rota de saúde retornou HTTP 200 em loopback pelo pool dedicado.

| Verificação | Resultado |
| --- | --- |
| Migração e proteção dos dados | SQLite privado, administrador único com Argon2id, esquema de sessões disponível e migração de MFA aplicada. A chave foi verificada e preservada ao repetir a preparação. |
| Cadastro e autenticação | Cadastro TOTP confirmado. Semente cifrada e códigos de recuperação armazenados como hashes. O acesso administrativo exigiu o segundo fator e o cookie foi trocado ao concluir o desafio. |
| Reutilização e proteção das requisições | O ensaio verificou CSRF e confirmou que duas tentativas simultâneas com o mesmo TOTP criaram uma única sessão administrativa. O código de recuperação funcionou uma vez e revogou a sessão anterior. |
| Recuperação por terminal | A CLI redefiniu a senha, revogou sessões e desafios anteriores e exigiu novo cadastro. O ensaio conferiu os eventos de auditoria e a invalidação da sessão no logout. |
| Isolamento | Configurações e serviços existentes preservados. Ambiente, banco e credenciais de teste descartados. |

A Etapa 3 está validada no escopo do ensaio HTTPS isolado. O build 000007 entregou a autenticação com segundo fator e a recuperação administrativa. Os limites e a retenção são tratados na Etapa 4. [Procedimento de validação](../installation/INSTALLATION.md#validar-totp-e-recuperação-administrativa)

## Etapa 4 · Limites de autenticação e retenção · build 000008

O painel aplica limites de cinco minutos por conta, IP e painel, compartilhados entre os workers PHP-FPM. HTTP `429` informa o tempo de espera por `Retry-After`. A auditoria reúne eventos de senha, MFA, recuperação, sessão e limites. A migração preserva o histórico e as sessões. A limpeza retém 30 dias no SQLite ativo, com CLI e timer systemd para futura ativação. [Decisão sobre limites e retenção](../decisions/0009-auth-limits-and-audit-retention.md)

Os quatro testes de integração PHP passaram no Windows com PHP 8.4. O CI Debian 13 confirmou dez tentativas admitidas e duas bloqueadas em logins concorrentes para a mesma conta, limitação por IP, origem independente, descarte seletivo de eventos antigos e validade das unidades systemd. Também executou novamente cadastro TOTP, recuperação e regressão da Fase 01. [CI da Fase 02](https://github.com/uilian-caetano/vps-control/actions/runs/51156049218) · [CI da Fase 01](https://github.com/uilian-caetano/vps-control/actions/runs/51156049178)

### Ensaio na VM Debian 13

O mantenedor executou pelo MobaXterm o ensaio da revisão `d19c2fa`. O SHA-256 do pacote foi confirmado. Nginx e PHP-FPM aprovaram as configurações temporárias, e o site respondeu HTTP 200 em loopback com o pool dedicado.

| Verificação | Resultado |
| --- | --- |
| Limites e expiração | Os testes automatizados na VM passaram para conta, origem, limite global e expiração das janelas. |
| Concorrência HTTPS | Das 12 tentativas para a mesma conta, 10 foram admitidas e 2 receberam HTTP `429`, em um lote de 0,28 s. O ensaio confirmou limite por IP, isolamento entre origens e desconsideração dos cabeçalhos de encaminhamento enviados pelo cliente. |
| Retenção e auditoria | A CLI removeu um evento expirado e preservou o evento recente. O ensaio conferiu os eventos de limite, a pseudonimização da origem e as unidades systemd em diretório temporário. |
| Regressão e isolamento | Cadastro TOTP, recuperação e logout passaram novamente. O ambiente temporário foi removido, com configurações e serviços existentes preservados. |

Os limites e a retenção da Etapa 4 estão validados no escopo do ensaio isolado. A ativação permanente do painel e do timer segue pendente. [Procedimento de validação](../installation/INSTALLATION.md#validar-limites-de-autenticação-e-retenção)

### Medição da autenticação no perfil Lite na VM Debian 13

O mantenedor executou pelo MobaXterm o ensaio da revisão `a5169f0`, com SHA-256 confirmado. A VM tinha 2 CPUs disponíveis, 967,1 MiB de RAM e 1.022,0 MiB de swap. O Argon2id usou 19.456 KiB, duas iterações e uma thread. Foram medidos 30 segundos em repouso e 30 segundos sob carga com Nginx e PHP-FPM temporários em HTTPS sobre loopback. Em sete rodadas, programadas a cada quatro segundos, dois clientes enviaram simultaneamente uma senha válida e uma inválida, com os limites de autenticação ativos.

| Métrica | Repouso | Carga de autenticação |
| --- | ---: | ---: |
| CPU da VM, média / pico amostrado | 1,6% / 2,6% | 2,0% / 7,0% |
| RAM estimada da VM, média / pico amostrado | 342,7 / 345,9 MiB | 370,6 / 374,8 MiB |
| Swap usada, média / pico amostrado | 0,0 / 0,0 MiB | 0,0 / 0,0 MiB |
| PSS do Nginx temporário, média / pico amostrado | 3,2 / 3,2 MiB | 3,2 / 3,2 MiB |
| PSS do PHP-FPM temporário, master e workers, média / pico amostrado | 12,3 / 12,3 MiB | 50,2 / 55,7 MiB |
| Pico de workers residentes do pool | 0 | 2 |
| Variação de `pswpin`, `pswpout` e `oom_kill` | 0, 0, 0 | 0, 0, 0 |

| Latência local | Amostras | Mediana | p95 | Máximo |
| --- | ---: | ---: | ---: | ---: |
| POST da senha | 14 | 50,0 ms | 87,2 ms | 87,2 ms |
| Login completo com TOTP até `/admin` | 7 | 72,0 ms | 135,4 ms | 135,4 ms |
| Tentativa com senha inválida | 7 | 61,3 ms | 87,3 ms | 87,3 ms |

Foram concluídos sete logins com TOTP e sete rejeições HTTP `401` esperadas, com zero respostas inesperadas. A RAM média da VM subiu 27,9 MiB sob carga e ficou abaixo de 500 MiB em repouso, a meta inicial do perfil Lite. O p95 coincidiu com o maior valor observado em cada série curta. A medição caracteriza o custo Argon2id atual nesse perfil local e de curta duração. Os serviços e as configurações existentes foram preservados, e o ambiente de ensaio foi removido. [Procedimento de medição](../installation/INSTALLATION.md#medir-a-autenticação-no-perfil-lite) · [CI da Fase 02](https://github.com/uilian-caetano/vps-control/actions/runs/51158603305)

### Critérios para o encerramento da Fase 02

| Critério | Evidência e situação |
| --- | --- |
| Primeiro administrador, migrações e recuperação de dados | Bootstrap e migrações validados. O teste de integração acrescenta uma cópia consistente do SQLite no esquema 4 com `VACUUM INTO` e verifica a integridade, a recuperação do administrador na cópia, a revogação do estado anterior e o novo cadastro TOTP. O banco de origem permanece válido. [SQLite · VACUUM INTO](https://www.sqlite.org/lang_vacuum.html#vacuuminto) |
| Autenticação, sessões, auditoria e consumo | Login com segundo fator, recuperação, limites, retenção e medição Lite validados no ambiente isolado da VM. |
| HTTPS administrativo no navegador e ativação permanente | O instalador verificou HTTPS com a CA da instalação, as unidades dedicadas e o timer ativo. Um cliente Windows validou o certificado e o IP pelo túnel. O mantenedor confirmou que importou a CA no Firefox e abriu `/admin` sem aviso de certificado. |
| Recuperação e rollback da instalação permanente | A falha inicial acionou a desativação automática. O ensaio posterior confirmou a desativação e a reativação das unidades dedicadas, a identidade do arquivo SQLite e o retorno de `/admin` no Firefox. |

A próxima ativação proposta fica restrita à VM de desenvolvimento. O ensaio deve usar um endereço administrativo em loopback, porta dedicada e acesso pelo túnel SSH autorizado. O certificado deve corresponder ao nome usado no navegador e ter confiança configurada para o teste. O site, o pool e o timer devem ter arquivos próprios. Antes da ativação, confirme destinos livres, valide a configuração candidata, registre o estado inicial dos serviços e verifique a restauração do banco com a chave guardada separadamente. [Nginx · Configuração HTTPS](https://nginx.org/en/docs/http/configuring_https_servers.html) · [Plano e riscos da Fase 02](../security/PHASE_02_PLAN.md)

O mantenedor autorizou a ativação permanente na VM DEV. O instalador usa instâncias dedicadas, verificação de colisões, HTTPS em `127.0.0.1:18443` e retenção pelo timer horário. O rollback desativa as unidades próprias e preserva os dados. O CI Debian 13 verificou o certificado e a sintaxe das configurações e unidades geradas, além de executar os ensaios de regressão. A execução sob o gerenciador systemd da VM exige evidência própria. [Procedimento de ativação](../installation/INSTALLATION.md#ativar-o-painel-dev-em-loopback) · [CI da Fase 02](https://github.com/uilian-caetano/vps-control/actions/runs/51187493481)

#### Primeira tentativa de ativação permanente na VM DEV

O bloco da revisão `6712dad` confirmou o SHA-256, validou o certificado e aprovou a sintaxe de Nginx e PHP-FPM. O administrador foi criado e as migrações de sessões, MFA, limites e auditoria foram concluídas. Na ativação, o instalador encerrou a espera com `socket PHP-FPM ou listener HTTPS não ficou pronto` e removeu o vínculo de habilitação do serviço web. A verificação posterior encontrou o PHP-FPM dedicado inativo. Os arquivos instalados e o banco criado permanecem disponíveis para diagnóstico.

A falha ocorreu antes do acionamento do serviço de limpeza e da habilitação do timer. Naquela tentativa, `Result=success` e `ExecMainStatus=0` do serviço de limpeza não comprovaram a execução. A tentativa de túnel usou literalmente `PORTA_SSH` e retornou `Bad port`. O Firefox exibiu falha de conexão em `/login`. A seção de reativação registra a validação posterior do navegador.

O journal registrou a falha do PHP-FPM ao abrir `/proc/self/fd/2` como arquivo de log, seguida de saída `78/CONFIG`. O Nginx dedicado perdeu a dependência do PHP-FPM, e as reinicializações atingiram o limite do systemd. A correção usa um arquivo regular no diretório de execução do serviço dedicado e acrescenta ao CI uma partida do PHP-FPM com `stderr` conectado a um socket Unix. [PHP · Configuração do FPM](https://www.php.net/manual/en/install.fpm.configuration.php)

O bloco de reparo guarda a configuração anterior, corrige a diretiva, limpa o estado de falha das unidades dedicadas e retoma a ativação com o banco, o administrador e o certificado existentes. O CI Debian 13 confirmou a partida do PHP-FPM com `stderr` conectado ao socket. [Retomada da ativação](../installation/INSTALLATION.md#retomar-a-ativação-após-a-falha-do-log-do-php-fpm) · [CI da Fase 02](https://github.com/uilian-caetano/vps-control/actions/runs/51190576136)

#### Reativação concluída na VM DEV

O SHA-256 do bloco da revisão `03654e0` foi confirmado. O reparo guardou a configuração anterior do PHP-FPM, reativou o painel com os dados existentes e confirmou o HTTPS em `127.0.0.1:18443` com a CA da instalação. A execução inicial do serviço de limpeza foi concluída. O systemd habilitou o painel e o timer e listou o próximo disparo para 20h no horário da VM. A verificação do bloco confirmou a preservação dos serviços e configurações existentes.

O mantenedor confirmou que abriu `/admin` no navegador pelo túnel SSH após o TOTP. Em uma verificação posterior no Windows, o cliente Python validou a CA e o IP `127.0.0.1` com TLS 1.3 e obteve HTTP `200` em `/healthz` e `/login`. A impressão digital SHA-256 da CA pública coincidiu com a registrada na instalação. O mantenedor confirmou a importação dessa CA no Firefox e a abertura de `/admin` sem aviso de certificado.

#### Disparo automático e rollback na instalação permanente

Antes da desativação, `systemctl list-timers` registrou em `LAST` o disparo das 20h de 22 de dezembro de 2026, no horário da VM. A próxima execução estava agendada para 21h. A captura confirma o disparo automático. O journal da execução naquele horário não aparece na evidência recebida. A primeira limpeza chamada diretamente na ativação e a verificação da retenção com dados sintéticos já constam neste relatório.

O ensaio confirmou o estado `inactive` do Nginx dedicado, do PHP-FPM dedicado e do timer após a desativação. A reativação voltou a confirmar HTTPS em loopback, a mesma impressão digital da CA e o timer habilitado. O bloco comparou o dispositivo e o inode do SQLite antes e depois e confirmou que era o mesmo arquivo. O mantenedor confirmou que `/admin` voltou a abrir no Firefox pelo túnel SSH. [Validação do timer e do rollback](../installation/INSTALLATION.md#confirmar-o-disparo-do-timer-e-testar-o-rollback)

### Encerramento

A Fase 02 está encerrada no escopo de desenvolvimento, na versão `0.2.0`, build `000009`. A VM Debian 13 DEV ficou com o painel permanente em HTTPS sobre loopback e com o timer ativo. O diagnóstico do emissor TLS no acesso direto ao GitHub pela VM e a homologação de capacidade em produção permanecem registrados para acompanhamento. [Estado do projeto](../../PROJECT_STATUS.md)
