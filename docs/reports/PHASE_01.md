# Fase 01 · Abertura

**Versão em desenvolvimento** 0.1.0 · **Build atual** 000003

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

A ativação de ponta a ponta pelo systemd no Debian 13, a instalação de pacotes e o rollback permanecem pendentes. [Decisão de arquitetura](../decisions/0004-agent-activation-and-staging.md) · [Guia de preparação](../installation/INSTALLATION.md)
