# Banco interno

SQLite está previsto para metadados do painel. MariaDB será opcional para bancos das aplicações hospedadas. O painel deve manter seus dados administrativos separados dos bancos de sites.

Domínios de dados previstos incluem usuários, sessões, sites, associações de domínios, filas de operações, auditoria, métricas, tarefas, backups e builds. Defina tabelas e índices conforme a primeira entrega que consumir cada domínio. Documente chaves, restrições, migração, retenção e recuperação junto da implementação.

`database/migrations/` guarda migrações versionadas. `database/schemas/` guarda referências de schema quando aplicável. `database/seeds/` guarda apenas dados de inicialização reproduzíveis, sem credenciais universais. Valide recuperação de dados e compatibilidade entre código e schema antes de liberar atualizações.
