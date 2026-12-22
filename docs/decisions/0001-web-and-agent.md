# ADR 0001 · Separação entre aplicação web e agente administrativo

**Estado** · Referência inicial do planejamento, com implementação futura.

**Contexto** · O painel precisa tornar operações Linux acessíveis a partir da interface, com um limite de privilégios entre a web e a administração do servidor.

**Decisão** · Usar um painel PHP sem privilégios root e um agente Python local conectado por socket Unix. O agente autoriza operações explícitas, valida o processo cliente e seus argumentos e aplica limites e auditoria.

**Consequências** · O contrato e as permissões do socket exigem testes independentes. A lista de operações e sua política serão definidas por módulo.
