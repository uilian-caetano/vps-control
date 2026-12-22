# Fase 01 · Arquitetura e instalador inicial

**Versão** 0.1.0 · **Build** 000004 · **Estado** encerrada no ambiente de desenvolvimento.

## Encerramento

| Entrega | Resultado |
| --- | --- |
| Preflight e pacotes base | Inspeção e dry-run com código 0 em Debian 13 amd64. Download APT confirmado. Pacotes base instalados com backup anterior, configuração verificada e serviços ativos. |
| Agente local | `ping` e rejeição de UID indevido validados. Instalação permanente, rollback e reinstalação confirmados na VM. O journal após reboot sustentou a ativação sob demanda. |
| Integração web inicial | HTTP 200 com Nginx temporário, FastCGI, PHP-FPM e gravação e leitura via PDO SQLite em memória. |
| Base Lite | 305,3 MiB em repouso e 306,0 MiB em carga, em média. Duas janelas de 30 s, 120 requisições bem-sucedidas a 4 req/s, p95 de 2,1 ms e swap sem uso. |
| Revisão | Código da entrega conferido contra a execução bem-sucedida do CI Linux. Sintaxe shell, testes aplicáveis ao Windows, integridade Git e exclusão de arquivos privados conferidas no encerramento. |

O fechamento cobre Debian 13 amd64 na VM de desenvolvimento. Permanecem pendentes o provisionamento HTTP permanente do painel, SQLite persistente com migrações e restauração, o diagnóstico da confiança TLS para o GitHub na VM e a homologação em outras arquiteturas, VPS real e carga prolongada. O rollback validado cobre o agente. O backup anterior à instalação dos pacotes base foi verificado quanto à leitura, com restauração ainda fora do ensaio.

[Plano e riscos da Fase 02](../security/PHASE_02_PLAN.md)

## Preflight · build 000002

Objetivo desta etapa: verificar pré-requisitos do ambiente sem modificá-lo e documentar a primeira interface entre o painel e o agente. Dependências de produção da etapa de instalação foram conferidas no catálogo do Debian 13.

- O [preflight](../../installer/debian/preflight.sh) oferece inspeção local e consulta de candidatos do APT. Os pisos do perfil Lite são provisórios.
- O [contrato do agente](../architecture/AGENT_PROTOCOL.md) define transporte, identidade, limites, respostas e a operação `ping` planejada.
- A [decisão de arquitetura](../decisions/0003-preflight-and-agent-contract.md) registra o recorte da entrega.

## Verificação desta entrega

A sintaxe e a interface foram verificadas no Git Bash. Ajuda, opção inválida e host incompatível retornaram os códigos esperados. Um ambiente simulado testou inspeção e dry-run bem-sucedidos, candidato APT ausente, porta ocupada, pouco espaço, arquitetura incompatível, caminho de instalação anterior e versão Debian incompatível.

### Validação na VM Debian 13

O mantenedor executou o script do commit `5f6556d`, reconstruído em um arquivo temporário e conferido com SHA-256. A sessão delegou os comandos ao usuário comum. A saída confirmou Debian 13 amd64, 2 CPUs, RAM, espaço e inodes acima dos pisos do perfil Lite, portas TCP 80 e 443 sem escuta e resolução de `deb.debian.org`.

| Verificação | Resultado |
| --- | --- |
| SHA-256 | OK |
| `--inspect` | Código 0, sem bloqueios |
| `--dry-run` | Código 0, sem bloqueios. O índice APT local apresentou candidatos para Nginx, PHP-FPM, extensão SQLite e Python. |

As tentativas anteriores pararam durante a obtenção do arquivo. O Wget da VM rejeitou o certificado do destino HTTPS por emissor desconhecido, e as tentativas com SFTP não encontraram o arquivo nos caminhos consultados. A transferência do conteúdo pelo próprio bloco de terminal permitiu validar o preflight sem alterar a confiança TLS. Esse ensaio não avaliou a confiança HTTPS para o GitHub nem o download de pacotes APT. O teste posterior de APT está documentado adiante.

O preflight foi executado na VM de desenvolvimento, que mantém o snapshot base.

## Agente local e preparação · build 000003

- `ping` aceita solicitações de um UID dedicado e retorna um único objeto JSON. O agente utiliza a credencial do kernel, fecha a conexão após a primeira resposta e limita mensagens, prazos e concorrência.
- `prepare_agent.py` inspeciona os destinos. Se houver colisões, preserva os arquivos existentes e interrompe a preparação. A área de revisão contém as unidades do systemd, o agente, as configurações de identidades e diretório e um manifesto SHA-256.
- Os testes em Linux exercitaram o socket Unix com clientes Python e PHP, rejeição de UID, prazo, formato e tamanho de mensagens. Os testes do instalador verificaram manifesto, conflitos, links simbólicos e limpeza após falha. O CI verificou a sintaxe das unidades e aplicou os arquivos de contas e diretório numa árvore descartável, confirmando o grupo dedicado e o modo `0750`. [Execução do GitHub Actions](https://github.com/uilian-caetano/vps-control/actions/runs/51122499043)

### Ensaio de ativação pelo systemd na VM Debian 13

O mantenedor executou no MobaXterm o ensaio com uma cópia conferida por SHA-256 do agente e das duas unidades do commit `ab482ca`. As unidades adaptadas usaram nomes, caminhos em `/run` e identidades de teste. O agente rodou com UID sem privilégios, separado do UID autorizado a enviar o `ping`.

| Verificação | Resultado |
| --- | --- |
| Integridade do agente e dos modelos | SHA-256 confirmado |
| Socket Unix temporário | Em escuta, modo `0660` |
| Serviço antes e depois do primeiro cliente | Inativo antes da conexão e ativado sob demanda pelo systemd |
| Cliente com UID autorizado | Resposta JSON com `ok: true` e `status: ok` |
| Cliente com UID não autorizado | Conexão encerrada sem resposta do protocolo |
| Encerramento | Unidades paradas e arquivos temporários removidos |

O ensaio validou a integração com o systemd e a autorização no socket Unix usando unidades temporárias. [Decisão de arquitetura](../decisions/0004-agent-activation-and-staging.md)

## Instalação permanente e rollback · build 000004

O instalador verifica destinos existentes, cria ou valida as contas definitivas e registra os arquivos publicados. Um conflito interrompe a instalação. O rollback desativa o socket, remove os arquivos cuja identidade e conteúdo correspondem ao registro e preserva as contas reservadas para reinstalação.

Os testes em Linux cobriram colisão antes de aplicar arquivos, tentativa de escrita concorrente, preservação de configuração editada, falha de ativação, recuperação de instalação interrompida e reinstalação. No runner Ubuntu, o systemd executou o agente com as contas definitivas, o socket respondeu ao `ping`, a rejeição de outro UID foi conferida e os arquivos do agente foram revertidos. A reinstalação reutilizou as contas. [Execução do GitHub Actions](https://github.com/uilian-caetano/vps-control/actions/runs/51127538148)

### Validação da instalação permanente na VM Debian 13

O mantenedor executou no MobaXterm o bloco de validação com os arquivos do instalador e do agente conferidos por SHA-256. O ensaio percorreu a instalação, o rollback e a reinstalação na mesma sessão.

| Verificação | Resultado |
| --- | --- |
| Instalação com as contas definitivas | Socket habilitado, modo `0660`, `ping` aceito para o UID autorizado e rejeitado para outro UID |
| Rollback | Unidades inativas, arquivos gerenciados removidos e IDs de serviço preservados no registro |
| Reinstalação | IDs reutilizados e resultados de `ping` e autorização repetidos |
| Configurações verificadas | Estado inicial dos caminhos de SSH, Nginx e PHP-FPM conferidos pelo bloco preservado |
| Estado final | Serviço ativo como `vps-control-agent`, socket ativo e `UnitFileState=enabled` |

### Verificação após reboot

O journal exibiu IDs distintos para o boot anterior e o atual. O ID do boot atual corresponde ao que foi exibido na verificação inicial. Os seguintes tempos são relativos ao boot atual.

| Tempo | Evento |
| --- | --- |
| 10,118 s | Socket Unix entrou em escuta |
| 54,569 s | systemd iniciou a ativação do serviço |
| 54,611 s | Serviço iniciou |
| 54,753 s | Agente registrou um `ping` autorizado com `outcome=ok` |

O systemd indicou `TriggeredBy=vps-control-agent.socket`, carregou o arquivo definitivo do serviço e mostrou `DropInPaths`, `WantedBy` e `RequiredBy` vazios. O intervalo de aproximadamente 44,45 s entre a escuta e o início da ativação, seguido do `ping` bem-sucedido, sustenta que o serviço foi ativado sob demanda pelo socket. A auditoria registra o UID do cliente e a operação, mas não identifica o programa que enviou a solicitação.

Isso explica o estado `running` do socket e o serviço ativo no começo do teste manual. A checagem do teste manual encerrou o bloco antes de enviar outro `ping`. [Guia de instalação](../installation/INSTALLATION.md) · [Decisão de arquitetura](../decisions/0005-agent-installation-rollback.md)

### Acesso aos repositórios APT na VM Debian 13

O mantenedor executou o teste em uma área temporária. O bloco chegou à mensagem de conclusão após atualizar os índices, consultar as versões candidatas, baixar os quatro pacotes e ler os metadados dos arquivos `.deb`. O APT informou 2.568 kB baixados.

| Pacote | Versão baixada em amd64 | Origem |
| --- | --- | --- |
| `nginx` | `1.26.3-3+deb13u12` | `trixie-security/main` |
| `php8.4-fpm` | `8.4.29-1~deb13u1` | `trixie-security/main` |
| `php8.4-sqlite3` | `8.4.29-1~deb13u1` | `trixie-security/main` |
| `python3` | `3.13.5-1` | `trixie/main` |

O teste confirmou o acesso às fontes APT configuradas e o download dos quatro pacotes por HTTP. A confiança TLS da VM no GitHub ficou fora da evidência do teste.

### Instalação dos pacotes base na VM Debian 13

A simulação foi repetida depois de atualizar os índices do sistema. O APT previu 12 pacotes novos, zero atualizações e zero remoções. As portas TCP 80 e 443 estavam sem escuta antes da instalação. O mantenedor criou um backup local dos caminhos de configuração existentes e do inventário de pacotes antes de aplicar o plano. O caminho particular do backup foi registrado apenas na documentação local.

| Verificação | Resultado |
| --- | --- |
| `dpkg-query` | Nginx `1.26.3-3+deb13u12`, PHP-FPM e PHP SQLite `8.4.29-1~deb13u1`, e Python `3.13.5-1` com estado `ii`. O Python já estava instalado. |
| `nginx -t` | Sintaxe e teste da configuração aprovados |
| `php-fpm8.4 -t` | Teste da configuração aprovado |
| Estado final | `nginx`, `php8.4-fpm` e `vps-control-agent.socket` ativos |

A evidência cobre a instalação dos pacotes e os testes de configuração e estado dos serviços.

### Integração HTTP, PHP-FPM e PDO SQLite na VM Debian 13

O mantenedor rodou o ensaio com um Nginx temporário em loopback e o socket Unix do PHP-FPM já em execução. O Nginx encaminhou a requisição por FastCGI e recebeu HTTP 200. O JSON confirmou `sapi=fpm-fcgi`, driver PDO `sqlite` e SQLite `3.46.1`. O valor lido do banco em memória foi o mesmo inserido pelo script.

O bloco conferiu as configurações de Nginx e PHP-FPM e os PIDs principais antes e depois. Ambos permaneceram iguais e a instância e os arquivos temporários foram removidos. A evidência cobre o fluxo com a configuração temporária e SQLite em memória. O provisionamento HTTP permanente do painel e a persistência em arquivo seguem fora deste ensaio.

### Medição inicial do perfil Lite na VM Debian 13

O mantenedor mediu 30 segundos em repouso e 30 segundos sob carga, com amostras a cada segundo. A VM tinha 967,1 MiB de RAM visível. A carga usou dois clientes locais, limitados a quatro requisições por segundo, contra uma instância temporária do Nginx que encaminhou as requisições ao PHP-FPM existente. Cada requisição gravou e leu um valor de teste via PDO SQLite em memória.

| Métrica | Repouso | Carga controlada |
| --- | --- | --- |
| CPU da VM, média / pico amostrado | 1,1% / 2,5% | 1,3% / 2,6% |
| RAM estimada da VM, média / pico amostrado | 305,3 / 305,5 MiB | 306,0 / 307,0 MiB |
| Swap usada, média / pico amostrado | 0,0 / 0,0 MiB | 0,0 / 0,0 MiB |
| Memória média do cgroup Nginx existente | 3,2 MiB | 3,2 MiB |
| Memória média do cgroup PHP-FPM | 10,6 MiB | 10,7 MiB |
| Memória média do cgroup agente | 7,2 MiB | 7,2 MiB |

Os contadores `pswpin`, `pswpout` e `oom_kill` ficaram estáveis nas duas janelas. Foram 120 requisições bem-sucedidas, sem falhas, a 4,00 req/s. A latência local foi de 1,2 ms na mediana, 2,1 ms no p95 e 5,7 ms no máximo. O bloco confirmou os PIDs e as configurações preservados e removeu a instância e os arquivos temporários.

A RAM da VM foi estimada por `MemTotal - MemAvailable`. As medições por cgroup descrevem os serviços existentes e não são adicionadas ao total da VM. O Nginx temporário e os clientes aparecem na medição global durante a carga. A base instalada ficou abaixo da meta inicial de 500 MiB em repouso, no escopo desta amostra curta e antes da implementação dos demais componentes do perfil Lite. A carga local com SQLite em memória não estabelece capacidade de produção.
