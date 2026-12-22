# ADR 0002 · Organização do repositório e inventário local

**Estado** · Adotada na Fase 00.

**Contexto** · O projeto começa com documentação e precisa acomodar componentes futuros e evidências privadas.

**Decisão** · Manter governança e versão na raiz, código e configuração por componente, documentação técnica agrupada por assunto e inventários em `.local/`. Usar `.gitkeep` nos diretórios reservados e regras de exclusão para chaves e estado local.

**Consequências** · A estrutura persiste ao clonar. Remova os marcadores ao adicionar conteúdo real. Workflows e configuração do Dependabot entram quando existirem verificações e ecossistemas aplicáveis.
