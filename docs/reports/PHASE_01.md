# Fase 01 · Abertura

**Versão em desenvolvimento** 0.1.0 · **Build atual** 000004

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

As tentativas anteriores pararam durante a obtenção do arquivo. O Wget da VM rejeitou o certificado do destino HTTPS por emissor desconhecido, e as tentativas com SFTP não encontraram o arquivo nos caminhos consultados. A transferência do conteúdo pelo próprio bloco de terminal permitiu validar o preflight sem alterar a confiança TLS. O acesso HTTPS da VM ao GitHub e o download efetivo de pacotes APT continuam fora da evidência desta execução.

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

### Primeira verificação após reboot

Na sessão após o reboot relatado, o socket apresentou `UnitFileState=enabled`, `ActiveState=active` e `SubState=running`. O agente já tinha `ActiveState=active` e um PID antes do `ping` de teste. A checagem que exige o estado `listening` antes da primeira conexão encerrou o bloco antes do envio do `ping`.

A captura mostra um único ID de boot. Ela documenta o socket habilitado e ativo na sessão observada, mas não fornece a comparação entre os boots nem demonstra que o `ping` foi o gatilho após o reboot. O próximo diagnóstico é consultar a sequência de eventos no journal, as dependências e a origem das unidades carregadas. O download de pacotes para o painel permanece pendente. [Guia de instalação](../installation/INSTALLATION.md) · [Decisão de arquitetura](../decisions/0005-agent-installation-rollback.md)
