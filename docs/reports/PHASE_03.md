# Fase 03 · Dashboard e monitoramento

**Versão em desenvolvimento** 0.3.0 · **Build** 000019.

## Etapa 1 · Coletor e testes de leitura

O coletor `agent/src/collect_metrics.py` roda em uma conta sem privilégios root e emite um objeto JSON. Lê CPU agregada, carga média, RAM, swap e tempo de atividade em `/proc`. Para o sistema de arquivos raiz, usa `statvfs` e informa capacidade em bytes e contagem de inodes. O espaço reservado do sistema de arquivos pode fazer a soma de espaço usado e disponível ficar abaixo da capacidade total.

A primeira amostra de CPU guarda os contadores e apresenta `null` para o percentual. A leitura seguinte calcula a diferença desde que a referência corresponda à mesma inicialização e que os contadores sejam válidos. Dados indisponíveis ficam como `null`, com exceção da disponibilidade opcional do agente, que informa `unavailable` quando o `ping` falha. A opção `--check-agent` reutiliza o socket Unix e o `ping` existente, com prazo máximo de dois segundos. O ensaio na VM usa o coletor sem essa opção para evitar acionar o agente permanente.

### Validar no Debian 13

O bloco offline do MobaXterm verifica o SHA-256 antes de extrair o coletor e os testes para uma pasta temporária. Ele executa os testes sintéticos com a conta `vps-control-panel` e compara duas amostras sob a mesma conta com `/proc` e `df`. O ensaio mede a porcentagem de CPU entre as duas leituras, verifica o estado das unidades e confere a preservação dos arquivos de configuração selecionados. Em uma cópia revisada do repositório, os comandos equivalentes são:

```sh
python3 -B -m unittest discover -s agent/tests -p test_collect_metrics.py -v
sudo /usr/bin/python3 -I -B tests/integration/collector_read_smoke.py
```

Para uma coleta avulsa, a partir de uma cópia acessível à conta do painel:

```sh
sudo runuser -u vps-control-panel -- /usr/bin/python3 -I -B agent/src/collect_metrics.py
```

Passe a saída anterior pela entrada padrão com `--previous-stdin` para obter o delta de CPU. O CI no Debian 13 aprovou os testes automatizados e a comparação com `/proc` e `df` sob a conta sem root. [CI da Fase 03](https://github.com/uilian-caetano/vps-control/actions/runs/51200822518)

### Resultado na VM Debian 13 DEV

O SHA-256 do bloco da revisão `c24a415` foi conferido. Os seis testes passaram, incluindo os casos de leituras ausentes ou parciais, contadores inválidos, reinício, espaço reservado e resposta do agente em socket de teste.

As duas amostras com `vps-control-panel` confirmaram CPU indisponível na primeira leitura e **5,69% de CPU** no intervalo seguinte. O ensaio registrou **967,1 MiB de RAM total** e **305,3 MiB usados** e confrontou RAM, swap, disco, inodes, carga média e tempo de atividade com as fontes do Debian. Esses valores descrevem o intervalo amostrado.

A comparação antes e depois confirmou a preservação das configurações selecionadas e do estado dos serviços. A Etapa 1 está validada no escopo de leitura na VM DEV. O histórico e a interface seguem em etapas separadas. [Plano da Fase 03](PHASE_03_PLAN.md)

## Etapa 2 · Histórico SQLite e retenção

Build 000011. O histórico oferece janelas de 1 h, 24 h e 7 dias. O teste sintético preenche 10.080 minutos, avança um minuto e confere o descarte do mais antigo. Também cobre concorrência, relógio atrasado, lacunas, banco desconhecido, permissões Unix e rollback da expiração em falha de escrita. [ADR 0010](../decisions/0010-metrics.md)

No Windows, 13 testes passaram e 10 foram pulados por requisitos de plataforma. O CI usa a opção --direct de tests/integration/metrics_periodic.py para conferir a gravação sem systemd. Na VM, a execução padrão solicita duas coletas com timer transitório de 60 s, confere intervalo de 55 a 65 s e CPU, remove o banco e compara configurações selecionadas e estado dos serviços. Nenhuma instalação permanente nesta etapa.

A revisão `a9ff354` passou no [CI Debian 13](https://github.com/uilian-caetano/vps-control/actions/runs/51202727319), incluindo a gravação direta no banco descartável. O pacote offline para a VM teve o conteúdo comparado à revisão, SHA-256 conferido e sintaxe validada com Bash e Python.

### Validação do histórico na VM Debian 13 DEV

O bloco confirmou o SHA-256 da revisão `a9ff354`. Os seis testes passaram em 0,192 s. A retenção de sete dias e as três janelas de consulta foram verificadas com datas sintéticas.

O timer transitório do systemd produziu duas amostras com **61 s de intervalo**, dentro da tolerância de 55 a 65 s. A primeira leitura deixou a CPU indisponível e a segunda indicou **5,2%** no intervalo. O SQLite privado tinha modo `0600` e 8.192 bytes com duas amostras.

O ensaio removeu o banco temporário e confirmou que as configurações selecionadas e o estado dos serviços monitorados permaneceram iguais. Etapa 2 validada em DEV. A operação contínua por sete dias e o tamanho do banco em uso prolongado ainda não foram medidos.

## Etapa 3 · Dashboard administrativo

Versão 0.3.0, build 000012. A rota autenticada `/admin` exibe CPU, RAM, swap, disco, carga, uptime, inodes livres e horários UTC. O painel mantém logout, revogação de sessões e renovação de códigos. Os gráficos e estilos são locais. [Decisão sobre janelas e alertas](../decisions/0011-dashboard.md)

A revisão `fbda796` passou no [CI Debian 13](https://github.com/uilian-caetano/vps-control/actions/runs/51204964417). O teste HTTPS com Nginx e PHP-FPM usa SQLite descartável e dados sintéticos. Confere bloqueio antes do segundo fator, histórico ausente, janela inválida, quatro gráficos nas três janelas, limites de pontos, alertas, recuperação e expiração sem renovação pela consulta automática. A sintaxe PHP 8.4 e o pacote offline também foram conferidos localmente.

O ensaio temporário da revisão `fbda796` passou na VM DEV. O mantenedor confirmou por captura os quatro gráficos, as três janelas, lacunas, limites de pontos, recuperação de alertas e expiração sem renovação automática. A suíte confirmou a limpeza e a preservação dos serviços e configurações verificados. Permanecem pendentes a conferência visual em navegador e a medição Lite com histórico cheio. O bloco automatizado encerra o site de teste ao final. A publicação no painel permanente e a ativação do coletor exigem autorização separada.

## Cadastro TOTP por QR Code · build 000013

A revisão `5174181` passou no [CI Debian 13](https://github.com/uilian-caetano/vps-control/actions/runs/51208281492). O ensaio HTTPS verificou a presença do QR no cadastro, a chave manual e a ausência do QR no desafio de uma conta já vinculada. Um teste local executou o script do formulário com canvas simulado e decodificou os pixels com jsQR para dois nomes fictícios de 8 e 64 caracteres. Os dados corresponderam ao URI esperado com SHA1, seis dígitos e período de 30 segundos.

Os blocos offline tiveram sintaxe Bash e Python conferida. O formulário compatível com a revisão DEV original passou na análise PHP 8.4. A simulação em arquivos temporários no Windows restaurou a rota original, com verificações do sistema e serviços simuladas. O mantenedor confirmou a atualização e o recadastro do Google Authenticator após recuperação na VM. A reversão do QR não foi exercitada na VM. [ADR 0012](../decisions/0012-totp-qr.md)

## Instalação permanente DEV · build 000014

O mantenedor autorizou a ativação. O instalador `installer/debian/manage_dashboard_dev.py` exige a rota da versão DEV corrigida com QR, confere a biblioteca e recusa destinos ocupados. Faz backup da rota em `/var/backups/vps-control-dashboard-000014/auth.php`. O timer inicia no boot e solicita uma coleta por minuto. A página só muda após leitura pelo PHP de duas amostras novas com 55 a 65 segundos de intervalo. O teste final confere HTTPS, configurações selecionadas e estado dos serviços. A configuração do painel, o banco de autenticação e o cadastro TOTP não são substituídos.

A ação `rollback` desabilita a coleta e restaura a rota anterior. Mantém o histórico e os arquivos de instalação para `reactivate`. Falhas de partida após a preparação também deixam os arquivos para nova tentativa. O instalador recusa alterações nos arquivos gerenciados antes de reativar ou reverter.

Quatro testes em árvore descartável com serviços simulados cobrem conflito, instalação, reversão, reativação, falta de amostras e falha na verificação do painel. A tentativa na VM está descrita abaixo.

## Correção da instalação DEV · build 000015

A tentativa com a revisão `fd59ae7` confirmou o SHA-256 e parou no pré-requisito de `src/resources/qrcode.js`, antes da criação do backup ou da ativação do timer. O recadastro do autenticador confirma o funcionamento do TOTP, mas não identifica a versão do formulário.

O pacote passa a incluir a biblioteca QR. O instalador aceita os hashes conhecidos da rota DEV original e da atualização QR, cria a biblioteca apenas quando ausente e recusa conteúdo local divergente. O backup fica em `/var/backups/vps-control-dashboard-000015/auth.php`. A reversão operacional mantém a biblioteca, os arquivos preparados e o histórico.

Sete testes locais passaram com serviços simulados, incluindo instalação sem biblioteca, reversão, reativação e preservação de arquivos desconhecidos.

### Instalação permanente validada na VM Debian 13 DEV

Na Etapa 3, a saída do MobaXterm confirmou o SHA-256 do pacote `e9786c4` e a conclusão da instalação do build 000015. O instalador conferiu a biblioteca QR e o backup da rota em `/var/backups/vps-control-dashboard-000015/auth.php`.

O systemd criou o vínculo em `timers.target.wants` para `vps-control-metrics.timer`. O timer ficou ativo e habilitado. O PHP executado como `vps-control-panel` leu duas amostras novas com **60 segundos de intervalo**, dentro da faixa de 55 a 65 segundos. A verificação final do HTTPS passou e a comparação das configurações selecionadas e do estado dos serviços monitorados não indicou alterações.

### Conferência visual no Firefox

Na Etapa 3 do build 000015, a captura de `/admin?range=1h` mostrou a página autenticada em duas colunas, com títulos e valores legíveis, escala comum de 0 a 100% e o período de 1 hora destacado. O eixo vai de 23h50 a 00h49 UTC. A última coleta exibida foi em 23/12/2026 às 00h48min33s UTC.

| Indicador | Leitura exibida |
| --- | --- |
| CPU | 1,4% |
| RAM | 32,5% · 315 de 967 MiB |
| Swap | 0,0% · 0 de 1.022 MiB |
| Disco raiz | 3,2% · 1.245 de 39.004 MiB |

Os quatro traçados aparecem à direita, em alturas coerentes com os valores. A janela reserva 60 posições de um minuto e deixa vazios os intervalos sem amostra. O traçado mais curto da CPU é compatível com o cálculo por diferença entre duas leituras. A linha de swap coincide com zero. A tela indicou “Nenhum alerta ativo”.

A captura confirma a renderização inicial no desktop. Para verificar a atualização automática, observar se o horário da coleta avança com a aba aberta, sem recarga manual. As janelas de 24 horas e 7 dias já passaram no ensaio automatizado com dados sintéticos e aguardam conferência visual. Permanecem pendentes a medição Lite com histórico cheio e a confirmação da coleta após reinício autorizado. A reversão operacional do dashboard foi testada apenas em simulação.

## Protocolo de validação do dashboard · build 000016

O build instalado permanece em 000015. Com o túnel ativo, abrir a janela de 1 hora no Firefox e observar duas mudanças de “Última coleta” sem recarregar ou trocar o intervalo. Registrar os horários, o avanço dos traçados e eventual mensagem de erro. Conferir depois as janelas de 24 horas e 7 dias. Um histórico recente pode ter poucos pontos.

Fechar a aba durante a medição. O ensaio `python3 -I -B tests/integration/panel_base_smoke.py --dashboard-lite` cria uma pilha HTTPS em loopback com bancos descartáveis e 10.080 amostras sintéticas. Mede 30 segundos de repouso e 30 de carga com dois clientes autenticados, 24 requisições de atualização e oito respostas por janela. Confere os limites de pontos e a expiração das sessões. A RAM da VM inclui a pilha temporária e o painel permanente. Os dados por processo descrevem Nginx e PHP-FPM temporários. Usar a média de repouso como referência para a meta inicial de aproximadamente 500 MiB. Registrar também swap, OOM, latências e tamanho do banco.

O reboot ocorre em comando separado após a conferência inicial. Antes e depois, verificar HTTPS, habilitação e atividade do timer, intervalo de 55 a 65 segundos, CPU e duas amostras recentes com o ID do boot atual. Comparar o primeiro ID com o último boot anterior encontrado no histórico e exigir um ID atual diferente. A verificação lê o banco privado em modo somente leitura. A reinicialização interrompe o SSH e o túnel.

Os blocos offline tiveram sintaxe conferida. A consulta de persistência passou com dois IDs simulados.

O [CI Debian 13](https://github.com/uilian-caetano/vps-control/actions/runs/51213081598) passou na revisão `c6766be` com o ensaio de 24 consultas HTTPS.

## Etapa 3 validada na VM Debian 13 DEV

O mantenedor confirmou a atualização automática dos gráficos no Firefox. O ensaio da revisão `c6766be` (build de testes 000016) validou as três janelas por HTTPS. A conferência visual documentada por captura cobre a janela de 1 hora. O painel permanente permanece no build 000015.

### Consumo Lite com histórico sintético

O pacote passou na conferência SHA-256. O ensaio usou 10.080 amostras sintéticas (cerca de 6,59 MiB), dois clientes e 30 segundos por cenário.

| Métrica | Repouso, média / pico | Carga, média / pico |
| --- | --- | --- |
| CPU da VM | 1,3% / 5,3% | 2,3% / 5,9% |
| RAM estimada da VM | 352,7 / 353,6 MiB | 341,1 / 358,0 MiB |
| Swap usada | 0 / 0 MiB | 0 / 0 MiB |
| PSS do Nginx temporário | 2,9 / 2,9 MiB | 2,9 / 2,9 MiB |
| PSS do PHP-FPM temporário | 11,7 / 11,8 MiB | 17,3 / 20,9 MiB |

A RAM média em repouso ficou 147,3 MiB abaixo da referência de 500 MiB. A média menor sob carga descreve a variação da VM inteira durante o ensaio curto. O PHP-FPM chegou a dois workers. Os contadores de entrada e saída de swap e de encerramentos por falta de memória ficaram inalterados.

| Janela | Respostas | Mediana | p95 e máximo |
| --- | ---: | ---: | ---: |
| 1 hora | 8 | 83,2 ms | 105,8 ms |
| 24 horas | 8 | 76,1 ms | 109,0 ms |
| 7 dias | 8 | 81,7 ms | 181,9 ms |

As 24 respostas trouxeram os quatro gráficos dentro dos limites de pontos e preservaram a expiração das sessões. Com oito observações por janela, o p95 pelo método empregado coincide com o máximo. O ambiente temporário foi removido e as configurações e serviços verificados foram preservados.

### Persistência após reinício

O ID de boot mudou. O ID anterior recuperado do SQLite coincidiu com o registrado antes do reinício. O banco permanente passou de 15 para 18 amostras e permaneceu com 20.480 bytes. Em ambas as verificações, as duas últimas amostras pertenciam ao respectivo boot e estavam separadas por 61 segundos. A leitura mais recente após o reinício tinha 4 segundos.

O HTTPS em loopback e o timer de auditoria passaram nas duas verificações. O timer de métricas estava ativo e habilitado, com serviço sob a conta do painel e saída 0. A Etapa 3 está validada no escopo DEV. A reversão do dashboard permanece testada apenas em simulação.

## Etapa 4 · Disponibilidade local e validade TLS

Build 000018, revisão `c15f7f2`. A Etapa 4 foi autorizada para implementação e ensaio isolado. A VM mantém o build 000015. [Decisão técnica, limites e reversão](../decisions/0013-local-health.md)

O monitor Python consulta apenas o endereço IPv4 de loopback e a rota fixa de saúde. A verificação do painel valida a CA local e a identidade do IP antes de usar o vencimento do certificado. O ensaio usa HTTP e HTTPS descartáveis. O dashboard autenticado informa disponibilidade, falhas por janela, recuperação, atraso e vencimento. Os modelos systemd ficam disponíveis para futura instalação autorizada.

### Evidências de desenvolvimento

- Windows com 16 testes Python aprovados e 11 pulados por requisitos Unix. A sintaxe das páginas passou em PHP 8.4.
- [CI do monitor no Debian 13](https://github.com/uilian-caetano/vps-control/actions/runs/51316494999) aprovado, incluindo destino fixo, rejeição de redirecionamento, timeout, TLS e retenção.
- [Integração e ensaio Lite](https://github.com/uilian-caetano/vps-control/actions/runs/51316495013) aprovados com duas sondas locais, desafio TOTP, alertas e histórico sintético. [Regressão da Fase 01](https://github.com/uilian-caetano/vps-control/actions/runs/51316495051) aprovada.
- Blocos offline conferidos por SHA-256, sintaxe Bash e compilação do Python. As falhas de certificado e a transição para recuperação são simuladas. O certificado curto e as consultas aos servidores temporários são reais.

### Aceite pendente na VM

1. Executar 04-01-saude-https.txt e conferir os testes, as respostas locais, o alerta de certificado curto, o isolamento, a recuperação, a autenticação e a limpeza.
2. Executar 04-02-saude-lite.txt e registrar tempo de sonda, RSS, tamanho do SQLite de 20.160 linhas, CPU, RAM, swap, OOM, latências e 24 respostas válidas. Comparar com a meta de aproximadamente 500 MiB em repouso e o ensaio da Etapa 3. Os tempos de carga medem a consulta aos históricos. O custo da sonda é observado separadamente no primeiro ciclo.
3. Executar 04-03-https-instalado.txt para conferir a resposta HTTPS e a validade TLS reais em modo de leitura, sem iniciar o timer. Confirmar as saídas antes de concluir a etapa. A ativação permanente e a Fase 04 continuam fora do escopo autorizado.

### Resultado da Etapa 4 na VM Debian 13 DEV

Os três blocos da revisão `c15f7f2` passaram na VM. No primeiro, quatro testes de destino fixo, rejeição de redirecionamento, certificado vencido e retenção terminaram com `OK`. As sondas HTTP e HTTPS temporárias responderam. O certificado de curta duração, as transições sintéticas de falha e recuperação, os alertas no painel autenticado e a limpeza do ambiente foram verificados. O primeiro ciclo levou 60,2 ms, com 51,8 ms de CPU e RSS máximo de 22.188 KiB.

No ensaio Lite, o primeiro ciclo levou 40,4 ms, com 32,0 ms de CPU e RSS máximo de 22.248 KiB. O histórico sintético teve 20.160 verificações em 647.168 bytes e o histórico de recursos teve 10.080 amostras em 690.995 bytes. Em 30 segundos de repouso, a VM registrou CPU média de 2,3% e RAM média de 352,0 MiB, com pico de 357,1 MiB. Sob carga, CPU média de 4,8% e RAM média de 334,0 MiB, com pico de 354,8 MiB. Swap, `pswpin`, `pswpout` e `oom_kill` ficaram em zero. As 24 respostas HTTPS passaram, com quatro gráficos, limites de pontos e prazos de sessão preservados. As medianas foram 242,3 ms em 1 h, 234,7 ms em 24 h e 240,5 ms em 7 dias. Os máximos respectivos foram 287,6, 440,1 e 286,6 ms. A média de RAM da VM inclui a pilha temporária e o painel permanente.

A sonda somente de leitura do painel instalado retornou `HTTPS local: ok` em 36 ms e informou vencimento em 22/12/2027 às 22h40min47s UTC, com 364 dias restantes no instante do teste. Os ensaios preservaram as configurações e serviços monitorados. A Etapa 4 está validada em ambiente temporário e por leitura do HTTPS real. A ativação permanente do monitor segue pendente.

### Ativação permanente do monitor local

O bloco offline da revisão `054502c` confirmou o SHA-256, criou o backup do dashboard e habilitou `vps-control-health.timer`. O instalador terminou com `RESULTADO: monitor local ativo, timer habilitado e dashboard atualizado.` O erro de sintaxe do Bash apareceu depois da conclusão, associado a um `)` adicional na entrada do terminal. Não há evidência de que tenha revertido a instalação. O monitor permanente precisa de conferência posterior de estado, último resultado e cartão no dashboard.

Na conferência posterior, `vps-control-health.timer` respondeu `active`, `vps-control-health.service` mostrou `Result=success` e `ExecMainStatus=0`, e `list-timers` exibiu o próximo disparo agendado. O comando `is-enabled` não produziu evidência legível porque recebeu um caractere `~` antes de `systemctl`. A imagem do cartão HTTPS local ainda não foi enviada.

### Conferência final da ativação permanente

O comando `systemctl is-enabled vps-control-health.timer` retornou `enabled`. O dashboard autenticado exibiu o cartão **HTTPS local** como **Disponível**. A última verificação mostrada ocorreu em 23/12 às 11h25min13s UTC, com 37 ms. A janela selecionada mostrou três verificações e zero falhas. O certificado apareceu como válido até 22/12/2027 às 22h40 UTC. Os gráficos de recursos continuaram visíveis. Assim, a instalação permanente e a integração visual da Etapa 4 estão validadas no escopo DEV.

### Persistência após reboot e reversão operacional

As capturas do mantenedor mostram dois IDs de boot distintos. Antes do reinício, o timer estava habilitado e ativo, o último serviço terminou com `Result=success` e `ExecMainStatus=0`, e o histórico continha 8 linhas com HTTPS `ok`. Após o reinício, o timer voltou habilitado e ativo, o serviço terminou com sucesso, e o histórico preservado passou a 10 linhas, com HTTPS `ok` recente. A persistência do monitor após reboot está validada na VM DEV.

O bloco de rollback da revisão `054502c` terminou com o painel anterior restaurado, timer desativado e histórico preservado. A primeira reativação falhou antes de alterar o painel: `systemctl is-enabled` devolveu código 1 para o estado esperado `disabled`, e o gerenciador tratou esse código como erro. A sessão SSH foi encerrada pelo `set -eu` do shell. O build 000019 corrigiu essa checagem e incluiu três testes de regressão.

O bloco offline corrigido da revisão `46ed000` confirmou o SHA-256 e terminou com `RESULTADO: monitor reativado, dashboard restaurado e histórico preservado.` A conferência na mesma captura mostrou `enabled` e `active` para o timer, `Result=success` e `ExecMainStatus=0` para o serviço, além do próximo disparo agendado. A reativação operacional está validada na VM DEV.

A captura posterior do cartão **HTTPS local** no dashboard mostrou **Disponível**, última verificação em 23/12 às 11h44min31s UTC em 62 ms, certificado válido até 22/12/2027 às 22h40 UTC, com 365 dias exibidos, e 13 verificações sem falhas no período selecionado. A integração visual após a reativação está confirmada. A Fase 03 fica encerrada no escopo DEV; a Fase 04 aguarda plano e aprovação.
