# Fase 01 · Abertura

**Versão alvo** 0.1.0 · **Build** 000002

Objetivo desta etapa: verificar pré-requisitos do ambiente sem modificá-lo e documentar a primeira interface entre o painel e o agente. Dependências de produção da etapa de instalação foram conferidas no catálogo do Debian 13.

- O [preflight](../../installer/debian/preflight.sh) oferece inspeção local e consulta de candidatos do APT. Os pisos do perfil Lite são provisórios.
- O [contrato do agente](../architecture/AGENT_PROTOCOL.md) define transporte, identidade, limites, respostas e a operação `ping` planejada.
- A [decisão de arquitetura](../decisions/0003-preflight-and-agent-contract.md) registra o recorte da entrega.

## Verificação desta entrega

A sintaxe e a interface foram verificadas no Git Bash. Ajuda, opção inválida e host incompatível retornaram os códigos esperados. Um ambiente simulado testou inspeção e dry-run bem-sucedidos, candidato APT ausente, porta ocupada, pouco espaço, arquitetura incompatível, caminho de instalação anterior e versão Debian incompatível. A primeira tentativa na VM Debian ficou inconclusiva. A captura mostra o bloco inserido e o retorno ao prompt, sem a confirmação SHA-256, o cabeçalho dos modos ou os códigos de saída. O endereço fixado ao commit respondeu com HTTP 200 no host de trabalho, com conteúdo correspondente ao SHA-256 esperado. A segunda tentativa, com mensagens do Wget habilitadas, identificou a falha no download HTTPS. A VM rejeitou o certificado de `raw.githubusercontent.com` por não reconhecer o emissor. A evidência não identifica qual certificado falta ou se há um intermediário de rede. O bloco terminou antes de conferir o SHA-256 ou executar os modos do preflight. A validação do script na VM permanece pendente. Para concluir essa etapa, use a sessão SSH verificada para transferir o arquivo local correspondente ao commit `5f6556d` e confira o SHA-256 no Debian antes de executá-lo.

A implementação do serviço do agente, a instalação de pacotes e a configuração do servidor permanecem pendentes. A VM de desenvolvimento manteve seu snapshot base e foi usada nesta sessão para fechar o inventário da Fase 00.
