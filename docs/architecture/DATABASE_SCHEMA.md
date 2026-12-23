# Banco interno

O SQLite é o banco interno do painel. MariaDB será opcional para bancos das aplicações hospedadas. O painel deve manter seus dados administrativos separados dos bancos de sites.

Domínios de dados previstos incluem usuários, sessões, sites, associações de domínios, filas de operações, auditoria, métricas, tarefas, backups e builds. Defina tabelas e índices conforme a primeira entrega que consumir cada domínio. Documente chaves, restrições, migração, retenção e recuperação junto da implementação.

`database/migrations/` guarda migrações versionadas. A migração `001_initial_administrator.sql` cria `administrators` com nome normalizado único, hash Argon2id e data de criação. `administrator_bootstrap` contém um registro único de conclusão, independente da linha do administrador. A CLI executa a migração e a criação dentro da mesma transação. O identificador da aplicação e `PRAGMA user_version` distinguem o banco do painel de esquemas desconhecidos.

A migração `002_admin_sessions.sql` adiciona `administrator_sessions`, com hash do identificador, referência opcional ao administrador, token CSRF e prazos. A referência nula indica uma pré-sessão de login. A exclusão da conta remove as sessões vinculadas por chave estrangeira. A migração é explícita e transacional.

A migração `003_administrator_mfa.sql` preserva o administrador e o hash de senha e invalida os cookies do fluxo anterior. `administrator_mfa_challenges` associa a pré-sessão à conta após a senha e guarda o limite de erros e a semente cifrada do cadastro pendente. `administrator_totp` guarda a semente cifrada e o maior passo aceito. `administrator_recovery_codes` guarda apenas hashes dos códigos disponíveis. `administrator_mfa_events` registra conta, evento e horário UTC em segundos. A retenção entra na etapa de auditoria. [Decisão sobre TOTP e recuperação](../decisions/0008-totp-and-admin-recovery.md)

A migração `004_auth_security.sql` cria `authentication_budgets` com escopo, chave pseudonimizada, contagem e vencimento. `security_audit_events` recebe o histórico de `administrator_mfa_events`, preservando o evento, o identificador, a conta e o horário, e passa a registrar também autenticação, revogação e limites. A referência ao administrador é opcional e a origem é pseudonimizada. O índice de horário permite remover eventos com mais de 30 dias em lotes. [Decisão sobre limites e retenção](../decisions/0009-auth-limits-and-audit-retention.md)

A migração `005_sites_inventory.sql` acrescenta `sites` e `site_domains` no mesmo banco privado do painel. Identificador e domínio principal são únicos; o domínio principal também entra em `site_domains`, que impede a associação do mesmo nome a outro site. `state=draft` significa apenas cadastro, sem conta, pool ou virtual host ativo. A migração é explícita e transacional, deve ser precedida de backup SQLite verificado e não modifica administradores, sessões ou auditoria. Não há retenção automática de sites; remoção e recuperação exigem operação futura com inventário e recursos do sistema consistentes.

`database/schemas/` guarda referências de schema quando aplicável. `database/seeds/` guarda apenas dados de inicialização reproduzíveis, sem credenciais universais. Valide recuperação de dados e compatibilidade entre código e schema antes de liberar atualizações.
