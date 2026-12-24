# Fase 04 · Sites, domínios, DNS, TLS e PHP

**Versão:** 0.4.0 em desenvolvimento. **Build inicial:** 000020. **Estado:** implementação em andamento; primeira entrega validada na VM.

O mantenedor autorizou a Fase 04 inteira. A VM Debian 13 DEV será usada inicialmente com nomes e certificados locais; não há domínio público disponível. [Plano e critérios de aceite](PHASE_04_PLAN.md) · [ADR 0014](../decisions/0014-sites-and-domains.md)

## Primeira entrega

Foram adicionados validadores puros para identificador, domínio e versão PHP, e modelos de pool PHP-FPM e virtual host HTTP restrito ao loopback. Três testes locais passaram no Windows, incluindo rejeição de path traversal, injeção em configuração, nome de IP e TLD de teste no modo público. Nenhum serviço ou arquivo da VM foi alterado por esta entrega.

### Validação na VM Debian 13 DEV

O mantenedor executou o bloco offline `04-01-validar-modelos.txt`. A saída mostrou `OK SHA-256 do ensaio da Fase 04`, três testes aprovados em 0,002 s e `RESULTADO: modelos locais validados; configurações existentes preservadas.` O ensaio usou diretório temporário, sem instalação permanente. A primeira entrega está validada no escopo de modelos e rejeição de entradas.

## Consulta DNS de leitura · build 000021

O componente DNS aceita apenas um `SiteSpec` validado, invoca `getent` com lista de argumentos e prazo máximo de três segundos por família e retorna endereços A/AAAA sem abrir conexões com eles. Dois testes locais passaram: destino fixo e rejeição de entrada/prazo inválidos. A consulta ainda não foi executada na VM nem integrada ao cadastro persistente.

## Staging e rollback de arquivos · build 000022

O preparador cria exclusivamente, sob uma raiz temporária privada, o virtual host Nginx, o pool PHP-FPM, um arquivo de teste e um manifesto com SHA-256. Recusa domínio repetido, destino ocupado, diretório pai simbólico e rollback de arquivo alterado. O ensaio de integração cria dois sites sintéticos, testa a sintaxe Nginx por configuração independente e remove um site sem afetar o outro. Oito testes locais passaram; o teste de symlink ficou reservado para Linux. Este estágio não cria contas, não recarrega serviços e não deve ser aplicado à raiz real.

### Validação do staging na VM Debian 13 DEV

O bloco offline `04-02-validar-staging-sites.txt` confirmou o SHA-256. Nove testes passaram em 0,023 s, incluindo a recusa de symlink no Linux. A configuração Nginx independente passou no teste de sintaxe para dois sites, e o rollback isolado preservou o segundo site e os serviços existentes. O resultado valida apenas o staging descartável, não o provisionamento permanente.

## Contas e permissões · build 000023

Cada site recebe nome de conta derivado de identificador validado e shell `/usr/sbin/nologin`. O plano de diretórios prevê raiz compartilhada sem listagem e diretório próprio acessível apenas ao UID do site e ao grupo `www-data`. Três testes locais passaram. O ensaio da VM usa `systemd-sysusers --dry-run` com configuração temporária e compara `/etc/passwd` e `/etc/group` antes e depois; não cria contas reais.

O mantenedor executou o pacote offline de dry-run duas vezes. Ambas as saídas confirmaram o SHA-256, os três testes e o resultado `OK duas contas de serviço distintas em dry-run; passwd e group preservados.` A política de contas também foi validada com contas reais no provisionamento do build 000024, descrito abaixo.

## Provisionador de contas e diretórios · build 000024

O provisionador root do DEV recebe apenas identificador e domínio validados, cria exclusivamente uma conta de serviço e diretórios dedicados sob `/srv/vps-control/sites`, sem ativar Nginx ou PHP-FPM. Um manifesto privado e uma trava serializam o cadastro e impedem domínio duplicado. A verificação confere UID/GID, shell sem login, propriedade e modos. O rollback remove apenas diretórios vazios e preserva a identidade reservada; a reativação reutiliza o UID/GID reservado.

O [CI Debian 13](https://github.com/uilian-caetano/vps-control/actions/runs/51376680650) passou com duas contas reais em container descartável: instalação, verificação de isolamento, recusa de rollback com conteúdo, rollback de diretórios vazios e reativação com o mesmo UID. O pacote offline `04-04-instalar-contas-sites-dev.txt` contém dois sites DEV `.test`, backup root privado de `/etc/passwd`, `/etc/group`, `/etc/shadow` e `/etc/gshadow`, instalação, rollback e reativação. SHA-256 e sintaxe do bloco foram conferidos localmente.

Na VM Debian 13 DEV, a captura do mantenedor confirma o SHA-256 da revisão `2e25097`, os seis testes aprovados, o backup privado em `/var/backups/vps-control-sites-000024`, a criação e verificação das contas `vps-site-fase4a` e `vps-site-fase4b`, o rollback dos diretórios vazios de `fase4b` com UID/GID reservados e a reativação seguida da verificação de ambas as contas. O bloco terminou com `RESULTADO: duas contas DEV e diretórios isolados ativos; rollback e reativação verificados.` A saída informa que Nginx e PHP-FPM não foram alterados. Não há evidência de teste funcional de Nginx/PHP-FPM com essas contas nesta etapa.

## Inventário administrativo · build 000025

A migração SQLite 005 cria cadastro privado de sites e associação de domínios, com unicidade e estado inicial `draft`. A rota `/sites` exige a sessão administrativa existente, HTTPS e CSRF. O formulário cadastra apenas nomes locais válidos; não solicita operação privilegiada nem afirma que o site esteja publicado. O código de autenticação e o timer de auditoria aceitam o esquema 5 sem perder o suporte ao esquema 4 durante a transição. Um comando CLI aplica a migração explicitamente sob a conta do painel.

No Windows, o teste de migração e inventário passou com dois sites sintéticos, domínio adicional, recusa de colisões e entradas inválidas, idempotência, integridade do SQLite e preservação dos dados administrativos. A regressão de limites e auditoria também passou. O [CI Debian 13](https://github.com/uilian-caetano/vps-control/actions/runs/51381790493) aprovou o mesmo teste. O mantenedor executou o bloco offline `04-05-validar-inventario-temporario.txt` na VM: o SHA-256 do build 000025 passou; o inventário, a unicidade, a transação e a migração passaram em banco descartável. A saída registrou `RESULTADO: inventário e migração validados em banco temporário; painel e serviços preservados.` A atualização do banco permanente segue pendente; nenhum banco da VM foi migrado por este ensaio.

A inspeção somente de leitura da VM confirmou o SQLite com `application_id=1448104771`, esquema 4 e `integrity_check=ok`. Os cinco hashes dos arquivos de painel coincidiram com a revisão anterior; os três destinos de inventário e o destino do backup estavam livres. PHP-FPM, web e timer de auditoria estavam ativos. Foi preparado um instalador offline que recusa divergência dos hashes, cria backup privado e consistente, instala código e migra para o esquema 5 sob a conta do painel. O rollback recusa descartar qualquer site ou domínio cadastrado e preserva alterações de sessões e auditoria. O [CI Debian 13 descartável](https://github.com/uilian-caetano/vps-control/actions/runs/51387384317) passou no ciclo de instalação, proteção contra perda de dados e rollback. Os blocos `04-07-instalar-inventario-dev.txt` e `04-07-rollback-inventario-dev.txt` foram preparados para o ensaio na VM descrito abaixo.

### Primeira instalação permanente e rollback

O mantenedor executou `04-07-instalar-inventario-dev.txt` na VM. O SHA-256 passou, o painel anterior estava ativo, o backup privado foi criado em `/var/backups/vps-control-sites-inventory-000025` e a migração 005 foi aplicada. A verificação HTTPS encontrou uma resposta inesperada em `/login`, portanto a primeira instalação **não foi validada**. O rollback automático restaurou o esquema 4 e o código anterior; a verificação do painel HTTPS e do timer voltou a passar, com sessões e auditoria preservadas conforme a saída. A captura não mostra o código HTTP nem o log do PHP-FPM; a hipótese principal é código PHP em cache após a troca de arquivos. O build 000026 passa a reiniciar o PHP-FPM antes da verificação e permite reativar usando o backup já existente. O [CI Debian 13](https://github.com/uilian-caetano/vps-control/actions/runs/51390363726) passou no ciclo de instalação, rollback e reativação protegida.

O mantenedor executou `04-08-reativar-inventario-dev.txt`: SHA-256 do build 000026 confirmado, backup privado conferido, migração 005 aplicada ou já presente e verificação do painel HTTPS e timer aprovada antes e depois. A saída terminou com `RESULTADO: inventário instalado; SQLite no esquema 5; serviços ativos.` O código e o banco permanentes ficaram instalados; a exposição da rota ainda precisava de teste.

O bloco de verificação somente de leitura confirmou esquema 5, `integrity_check=ok`, zero sites, backup privado presente e três unidades ativas. `/healthz` e `/login` retornaram HTTPS 200, mas `/sites` retornou 404. A causa foi localizada na allowlist de rotas da configuração Nginx independente do painel, que ainda continha apenas as rotas das fases anteriores. A aplicação PHP não recebeu a requisição. O build 000027 estende apenas essa allowlist, exige o hash da configuração anterior, salva cópia privada, testa a sintaxe e restaura a configuração se a verificação falhar. O [CI Debian 13](https://github.com/uilian-caetano/vps-control/actions/runs/51393422135) passou no teste da mudança restrita.

O mantenedor executou `04-10-habilitar-rota-sites.txt` na VM. A saída confirma SHA-256 do build 000027, `nginx -t` com sintaxe válida e `RESULTADO: rota /sites ativa; HTTPS local e serviços verificados.` A verificação do instalador exige resposta 303 da rota sem sessão, além de `/healthz` e `/login` com HTTP 200; assim a allowlist e a proteção por autenticação estão validadas em nível HTTP. A captura não comprova a renderização da página com sessão nem o cadastro de rascunho. O backup da configuração fica em `/etc/vps-control-panel/site.conf.before-sites-000027` e o bloco de rollback está disponível em `.local/reports/04-10-rollback-rota-sites.txt`.

O primeiro teste de leitura do rascunho `fase4a` encontrou SQLite no esquema 5 com integridade `ok`, mas nenhuma linha para esse identificador e nenhum domínio associado. O bloco terminou com `FALHA: rascunho divergente`. A captura posterior do Firefox mostra a página `/sites` após login com um rascunho visível sob outro identificador. O resultado anterior decorre de consultar um nome diferente do cadastrado. A imagem comprova a renderização autenticada e a presença de um rascunho; não comprova a operação privilegiada de instalação, que ainda não foi iniciada.

## Navegação administrativa · build 000028

A visão geral e a página de sites receberam um menu principal com links visíveis para ambas as áreas e indicação da página atual. A página de sites passou a usar o mesmo cabeçalho, usuário e logout do painel. O texto do formulário esclarece que o rascunho não consulta DNS nem ativa o site. O teste local renderizou as duas páginas, conferiu os links e passou junto com o teste de migração e inventário. Foram preparados blocos offline em `.local/reports/04-12-instalar-menu-dev.txt` e `.local/reports/04-12-rollback-menu-dev.txt`, com SHA-256, conferência do código instalado, backup root privado, reinício do PHP-FPM dedicado e verificação HTTPS. A instalação e a aparência final na VM aguardam evidência do mantenedor.

### Correção do instalador · build 000029

O primeiro bloco offline confirmou o SHA-256, mas recusou a instalação ao encontrar hash divergente em `src/resources/admin.php`. A captura mostra `auth.php` com o hash esperado e os serviços PHP-FPM e web ativos. A leitura do template instalado confirma as âncoras antigas do menu e o funcionamento do dashboard; a diferença exata do hash não foi identificada. O instalador corrigido exige o hash observado na VM e altera somente as três âncoras de estilo e navegação no template existente. Todo o restante do arquivo é preservado, com backup privado e rollback verificado. Os blocos corrigidos estão em `.local/reports/04-13-instalar-menu-corrigido-dev.txt` e `.local/reports/04-13-rollback-menu-corrigido-dev.txt`. Ainda falta executar o bloco corrigido e conferir as duas páginas no Firefox.

O segundo bloco, build 000029, também recusou o arquivo antes da cópia. A transcrição do hash anterior continha apenas 59 caracteres. O build 000030 usa os 64 caracteres observados na captura e valida o formato do hash no início da instalação. Novos blocos offline estão em `.local/reports/04-14-instalar-menu-dev.txt` e `.local/reports/04-14-rollback-menu-dev.txt`. Nenhuma das duas tentativas anteriores alterou o código instalado; as capturas ainda mostram a interface antiga.

O mantenedor executou o bloco corrigido na VM. A saída confirma `OK SHA-256 da correção build 000030` e `RESULTADO: menu do painel instalado; HTTPS e serviços preservados.` O instalador compara o código anterior, mantém backup privado, reinicia somente o PHP-FPM dedicado e verifica `/healthz`, `/login`, `/admin` e `/sites` em HTTPS local. A captura não mostra as páginas após a instalação; a aparência e a navegação interativa ainda aguardam conferência no Firefox. O rollback do menu está preparado, mas não foi exercitado nesta execução.

As capturas seguintes do Firefox mostram `/admin` com o cabeçalho, as opções **Visão geral** e **Sites**, a seção atual destacada e os quatro gráficos ainda preenchidos com dados recentes. Em `/sites`, o mesmo cabeçalho e menu aparecem com **Sites** destacado; o rascunho permanece listado e o formulário informa que o cadastro não consulta DNS nem ativa o site. Isso valida a renderização visual nas duas rotas autenticadas. O clique entre elas não foi documentado separadamente, e o rollback do menu continua sem ensaio na VM.

## Associação do inventário à conta · build 000031

O comando `bind_site_inventory.py` aceita um identificador, lê domínio e estado no SQLite privado e recusa esquema diferente de 5, banco alterado, registro não local, ausência do domínio principal ou estado inesperado. Sob a trava do provisionador, confere o manifesto, a identidade Linux e os diretórios do site. Apenas depois invoca um processo sob a conta `vps-control-panel` para a transição condicional `draft` → `reserved`. Divergência do domínio ou alteração concorrente deixa o rascunho inalterado. Nenhum serviço é ativado nesta etapa.

O [CI Debian 13](https://github.com/uilian-caetano/vps-control/actions/runs/51405746959) passou nos testes da associação e nas regressões da Fase 04. O bloco offline `.local/reports/04-15-validar-associacao-inventario-dev.txt` verifica o SHA-256, executa os testes e copia o SQLite permanente para um diretório temporário privado. Insere apenas na cópia um rascunho sintético correspondente à conta DEV já provisionada, faz a associação e verifica o estado resultante. Na VM, a captura confirma `OK SHA-256 da associação build 000031`, quatro testes aprovados e o resultado de associação da conta DEV ao rascunho na cópia temporária. A saída registra preservação do SQLite permanente, dos serviços e das configurações. Nenhum registro do banco permanente foi associado por este ensaio.

## Runtime isolado de site · build 000032

Foi preparado um ensaio para o provisionamento já existente no DEV. O código gera a partir de `SiteSpec` um pool PHP-FPM e um virtual host Nginx em árvore temporária sob `/run`, altera apenas os caminhos e a porta dessa árvore, testa a sintaxe, inicia processos separados e faz uma consulta HTTP com `Host` fixo. A resposta exige HTTP 200 e o PHP deve criar um arquivo cujo UID seja o da conta do site. O ensaio encerra os processos, remove a árvore temporária e confere o estado dos serviços permanentes. O [CI Debian 13](https://github.com/uilian-caetano/vps-control/actions/runs/51575856144) passou com conta real em container descartável. O bloco offline está em `.local/reports/04-16-validar-runtime-sites-dev.txt`.

Na VM Debian 13 DEV, o mantenedor executou o bloco. Após a autenticação `sudo`, a saída confirmou `OK SHA-256 do ensaio runtime build 000032`, HTTP 200 no virtual host temporário e execução do PHP sob UID dedicado. O bloco terminou com `RESULTADO: Nginx e PHP-FPM temporários validados; configurações e serviços permanentes preservados.` O primeiro prompt de `sudo` recebeu uma tentativa inválida, seguida de execução bem-sucedida; isso não altera o resultado técnico do ensaio. A configuração permanente ainda não foi instalada.

## Associação permanente e HTTP local · build 000033

O preflight da VM Debian 13 confirmou esquema 5 íntegro, ausência do rascunho sintético, conta DEV ativa, quatro unidades de serviço ativas, destinos livres e portas 8080/8444 sem listener. A configuração Nginx inclui `sites-enabled`. Nenhum arquivo foi alterado pelo preflight.

O instalador preparado cadastra ou confere o rascunho `fase4a.test` sob a conta sem privilégios do painel, guarda backup consistente do SQLite em diretório root privado e usa o comando de associação já ensaiado para marcar o estado `reserved`. A reversão volta o estado a `draft` sem apagar o registro ou restaurar por cima de sessões e auditoria. O ativador separado cria somente arquivos exclusivos para esse site, valida Nginx e PHP-FPM, recarrega os dois serviços, exige HTTP 200 pelo Host local e então muda o inventário para `active`. Seu rollback remove as configurações próprias e retorna a `reserved`, preservando o conteúdo do site. Ambos recusam colisões e divergências.

Blocos offline preparados: `.local/reports/04-18-associar-site-dev.txt`, `.local/reports/04-18-rollback-associacao-site-dev.txt`, `.local/reports/04-19-ativar-site-http-dev.txt` e `.local/reports/04-19-rollback-site-http-dev.txt`. O [CI Debian 13](https://github.com/uilian-caetano/vps-control/actions/runs/51579904779) passou nos testes e regressões da Fase 04. A saída da VM recebida para o ativador HTTP confirma SHA-256, quatro serviços ativos, testes de sintaxe de PHP-FPM e Nginx e `RESULTADO: site DEV HTTP em loopback ativo; inventário e serviços verificados.` O ativador exige o inventário em `reserved`; assim a associação é inferida, mas a saída própria do bloco de associação não foi recebida. A porta HTTP está em loopback. O rollback e a persistência após reboot ainda não foram ensaiados na VM.

## TLS local do site DEV · build 000034

O instalador de TLS duplica somente o virtual host sintético, adicionando o listener `127.0.0.1:8444` com certificado para `fase4a.test` assinado por CA local privada. A CA e a chave do site ficam em diretório root privado. O bloco confere o hash da configuração HTTP instalada, os serviços e o inventário antes de mudar Nginx. Faz backup privado da configuração, testa `nginx -t`, recarrega Nginx e verifica HTTPS 200 com validação da CA e do nome. Em falha restaura a configuração HTTP. O rollback preserva os certificados para reativação, e a reativação HTTP também reutiliza o arquivo do site depois de rollback. O [CI Debian 13](https://github.com/uilian-caetano/vps-control/actions/runs/51581626111) passou nos testes de configuração, recusa de alteração divergente e reativação HTTP.

Na VM, a saída recebida confirma `OK SHA-256 do TLS local build 000034`, quatro serviços ativos e `RESULTADO: HTTPS DEV em loopback ativo, certificado local validado; HTTP e painel preservados.` O instalador exige uma consulta HTTPS 200 com CA e nome verificados antes desse resultado. Os blocos privados estão em `.local/reports/04-20-*` e `.local/reports/04-22-verificar-site-tls-dev.txt`.

A conferência independente encontrou inventário `active`, Nginx, PHP-FPM e painel ativos, HTTPS 200 com SAN `fase4a.test` e vencimento em 22/06/2027. A conta do site `fase4b` não pôde ler o arquivo de `fase4a`. O `getent ahostsv4 fase4a.test` ultrapassou 3 s e provocou uma exceção no bloco antes de imprimir `RESULTADO`. Isso indica resposta DNS local indisponível dentro do limite, não falha do HTTPS; o bloco privado foi ajustado para capturar e informar o timeout de cada família sem mudar o resolvedor.

O mantenedor repetiu o bloco ajustado na VM: inventário `active`, quatro unidades ativas, HTTPS 200 com SAN e vencimento esperados, isolamento confirmado, `ahostsv4` e `ahostsv6` com `tempo esgotado`, e `RESULTADO` final. O domínio `.test` não tem resolução local comprovada; o acesso HTTPS foi validado por SNI e Host fixos em loopback.

O rollback TLS retornou ao HTTP local preservando os certificados privados, e a reativação TLS seguinte passou; ambas as saídas confirmam SHA-256 e quatro serviços ativos. A medição Lite na VM registrou RAM estimada de 308,1 MiB em repouso e 315,1 MiB em carga, CPU de 2,1% e 4,1%, swap 0 MiB, zero OOM novo e 24 respostas HTTPS 200 com mediana de 19,8 ms e máximo de 47,7 ms. O Boot ID antes e depois do bloco de verificação foi o mesmo, `f5f2ed80-40c3-40de-83f7-f3b79a691a31`. Portanto, ainda não há evidência de reboot real; o teste de persistência não foi marcado como concluído. O bloco privado `04-24b-confirmar-reboot-site-dev.txt` exige ID diferente e verifica novamente o inventário e o HTTPS.

A tentativa seguinte de confirmação retornou `PENDENTE: Boot ID não mudou`; a sessão SSH foi encerrada com `logout` e reaberta, sem evidência de `sudo reboot`. Essa reconexão não atende ao critério de persistência da VM.

Na confirmação posterior, o Boot ID mudou de `f5f2ed80-40c3-40de-83f7-f3b79a691a31` para `0637bd0a-1940-414a-8c86-da001b9213c0`. As quatro unidades estavam ativas, e o bloco validou o inventário e o HTTPS local depois do reboot real. A saída terminou com `RESULTADO: Boot ID mudou; inventário e HTTPS local preservados após reboot real.` A persistência está comprovada no DEV.

No ensaio de rollback completo, a primeira captura mostra o rollback TLS recusado com `FALHA: arquivo de site alterado: /etc/nginx/sites-available/vps-site-fase4a.conf`. A recusa ocorreu antes de alterar a configuração. As capturas seguintes mostram rollback HTTP com sintaxe Nginx e PHP-FPM válidas e inventário `reserved`, depois reativação HTTP com serviços ativos e, por fim, reativação TLS com certificado local validado. Como a captura da passagem de TLS para HTTP entre a recusa e o rollback HTTP não foi recebida, a causa do hash divergente permanece indeterminada.

A conferência de leitura final passou: SHA-256 da configuração TLS `76f6a46078c4c1621431528232acb0e4ed904bd9e760a4f586103608763aec63`, inventário `('active', 'fase4a.test')`, quatro serviços `active` e HTTPS 200. O bloco terminou com `RESULTADO: runtime HTTP e TLS reativados; inventário, configuração e serviços íntegros.` Isso confirma o estado operacional após o ciclo; não determina a causa da recusa inicial do rollback TLS.

## Falhas isoladas e política de emissão · build 000035

Na VM DEV, o ensaio temporário `04-28-validar-falhas-isoladas-dev.txt` terminou com `RESULTADO`: Nginx recusou uma diretiva inválida em arquivo sob `/run`, o cliente TLS recusou um nome diferente do SAN, e os arquivos, o inventário e os quatro serviços permanentes conservaram o estado inicial. Nenhum serviço foi recarregado pelo ensaio.

A política pura `site_public_policy.py` bloqueia domínios locais, IPs não globais, DNS indisponível, resposta de outro domínio e divergência entre A/AAAA e o inventário de IPs aprovado. Ela apenas avalia dados; não emite certificado nem altera a VM. Os testes sintéticos locais e o [CI Debian 13](https://github.com/uilian-caetano/vps-control/actions/runs/51592715958) passaram. Na VM Debian 13, o bloco offline `04-29-validar-politica-publica-offline.txt` concluiu seis testes em 0,011 s e terminou com `RESULTADO: política de DNS público e emissão recusou entradas inseguras; VM preservada.` A saída enviada não inclui a linha inicial do SHA-256; o bloco a confere antes de executar os testes. A emissão ACME HTTP-01 e a renovação requerem domínio controlado e QA com porta 80 pública, conforme a [documentação da Let's Encrypt](https://letsencrypt.org/docs/challenge-types/) e a [documentação do Certbot](https://eff-certbot.readthedocs.io/en/latest/man/certbot.html).

## Modelo inerte de desafio ACME · build 000036

O modelo `site_acme_plan.py` confere novamente a política de DNS/IP e produz um virtual host Nginx exclusivo para HTTP-01 na porta 80 e um vetor de argumentos `certbot certonly --webroot`. O caminho do desafio deriva apenas do identificador validado; o restante das rotas retorna 404. Contato inválido, domínio local ou DNS divergente são recusados. O código não grava configuração, não abre porta e não contata ACME. Os testes locais e o [CI Debian 13](https://github.com/uilian-caetano/vps-control/actions/runs/51595971054) passaram, inclusive a sintaxe Nginx. Na VM Debian 13, o bloco offline `04-30-validar-modelo-acme-offline.txt` concluiu oito testes em 0,037 s e terminou com `RESULTADO: modelo HTTP-01 e argumentos Certbot validados em /run; nenhum serviço alterado.` O instalador público, a emissão, a renovação e o rollback ainda dependem de domínio controlado e ambiente QA.

## Verificação prévia do certificado · build 000037

O validador `site_acme_certificate.py` confere arquivos regulares e chave privada restrita, cadeia confiável, finalidade `sslserver`, nome do domínio, ao menos 30 dias de validade e correspondência criptográfica entre certificado e chave. Ele não toca Nginx ou certificados da VM. Os testes criam CA e certificados sintéticos em diretório descartável e tentam nome incorreto, prazo curto, chave diferente e symlink. O Windows não executa OpenSSL nesses testes; o [CI Debian 13](https://github.com/uilian-caetano/vps-control/actions/runs/51598418850) passou com OpenSSL. O bloco offline `04-31-validar-certificado-publico-offline.txt` foi preparado para repetir o ensaio na VM. Ainda faltam implantação, renovação e rollback com domínio controlado em QA.

## Pendente

Apurar, se necessário, a sequência do rollback TLS inicialmente recusado. Quando houver domínio controlado e QA, implementar e homologar a emissão ACME e a renovação. O DNS `.test` não respondeu dentro do limite; seu estado foi registrado sem modificar o resolvedor. A fase não está encerrada.
