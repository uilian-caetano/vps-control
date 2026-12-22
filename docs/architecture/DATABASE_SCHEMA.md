# Banco interno

O SQLite é o banco interno do painel. MariaDB será opcional para bancos das aplicações hospedadas. O painel deve manter seus dados administrativos separados dos bancos de sites.

Domínios de dados previstos incluem usuários, sessões, sites, associações de domínios, filas de operações, auditoria, métricas, tarefas, backups e builds. Defina tabelas e índices conforme a primeira entrega que consumir cada domínio. Documente chaves, restrições, migração, retenção e recuperação junto da implementação.

`database/migrations/` guarda migrações versionadas. A migração `001_initial_administrator.sql` cria `administrators` com nome normalizado único, hash Argon2id e data de criação. `administrator_bootstrap` contém um registro único de conclusão, independente da linha do administrador. A CLI executa a migração e a criação dentro da mesma transação. O identificador da aplicação e `PRAGMA user_version` distinguem o banco do painel de esquemas desconhecidos.

A migração `002_admin_sessions.sql` adiciona `administrator_sessions`, com hash do identificador, referência opcional ao administrador, token CSRF e prazos. A referência nula indica uma pré-sessão de login. A exclusão da conta remove as sessões vinculadas por chave estrangeira. A migração é explícita e transacional.

`database/schemas/` guarda referências de schema quando aplicável. `database/seeds/` guarda apenas dados de inicialização reproduzíveis, sem credenciais universais. Valide recuperação de dados e compatibilidade entre código e schema antes de liberar atualizações.
