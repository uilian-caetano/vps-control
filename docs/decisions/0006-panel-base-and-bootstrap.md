# ADR 0006 · Base isolada do painel e bootstrap transacional

**Estado** · Adotada na primeira entrega da Fase 02.

O site de validação fica em loopback, com raiz em `src/public` e encaminhamento para um pool FPM dedicado apenas na rota `/healthz`. O socket FastCGI usa modo `0600` para o usuário do Nginx. O PHP roda com a identidade do painel e a base de teste fica longe da raiz web.

A inicialização parte de um banco SQLite vazio ou identificado como do projeto. O utilitário local exige a conta do painel, diretório `0700`, arquivo `0600` e terminal interativo. Uma transação imediata inclui a migração, o primeiro administrador e o registro permanente de conclusão. O usuário usa um nome ASCII normalizado e a senha é armazenada em hash Argon2id. A recuperação posterior terá um fluxo próprio para preservar a regra de uso único.

A validação provisiona site, pool e banco temporários. A ativação permanente dependerá das etapas de autenticação, recuperação e TLS previstas no plano.
