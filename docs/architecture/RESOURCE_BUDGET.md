# Orçamento de recursos

| Perfil | RAM alvo | Composição planejada |
| --- | --- | --- |
| Lite | 1 GB | PHP-FPM sob demanda, SQLite, agente, firewall, Fail2Ban, tarefas, métricas básicas e backup externo |
| Standard | 2 GB | Lite com processos e histórico ampliados, além de MariaDB opcional |
| Complete | 4 GB ou mais | Serviços opcionais, maior concorrência, automação e migração |

No perfil Lite, a meta inicial é cerca de 500 MiB ou menos em repouso, com coleta de métricas a cada 60 segundos e sete dias de retenção. Limite tarefas pesadas simultâneas. MariaDB e e-mail começam desativados nesse perfil.

O instalador deverá detectar CPU, arquitetura, memória, swap, disco, inodes e serviços existentes antes de dimensionar PHP-FPM e outros limites. Na homologação, meça RAM, swap, OOM, CPU, disco, latência e concorrência em repouso, sob carga e durante manutenção. Registre método, composição, carga e resultados por perfil. Nenhuma medição do painel foi realizada na Fase 00.
