# ADR 0003 · Preflight independente e contrato local inicial

**Estado** · Adotada na abertura da Fase 01.

**Contexto** · A instalação futura precisa avaliar instalações existentes e ambiente Debian antes de qualquer alteração. O cliente web e o agente também precisam de uma fronteira verificável antes que o painel solicite operações administrativas.

**Decisão** · Entregar um preflight em shell com utilitários do sistema base. O modo de inspeção coleta requisitos e o modo dry-run também consulta o índice APT local. Manter o contrato inicial do agente em `AF_UNIX` com uma operação de saúde sem privilégios, enquadramento limitado e autenticação do cliente por credenciais do socket.

**Consequências** · Ambos os modos do preflight podem rodar como usuário comum. Um sistema que passe na checagem ainda precisa de homologação para instalação. Antes de ativar o agente, implementar o contrato e demonstrar permissões, prazos e isolamento.
