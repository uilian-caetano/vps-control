# Orçamento de recursos

| Perfil | RAM alvo | Composição planejada |
| --- | --- | --- |
| Lite | 1 GB | PHP-FPM sob demanda, SQLite, agente, firewall, Fail2Ban, tarefas, métricas básicas e backup externo |
| Standard | 2 GB | Lite com processos e histórico ampliados, além de MariaDB opcional |
| Complete | 4 GB ou mais | Serviços opcionais, maior concorrência, automação e migração |

No perfil Lite, a meta inicial é cerca de 500 MiB ou menos em repouso, com coleta de métricas a cada 60 segundos e sete dias de retenção. Limite tarefas pesadas simultâneas. MariaDB e e-mail começam desativados nesse perfil.

O instalador deverá detectar CPU, arquitetura, memória, swap, disco, inodes e serviços existentes antes de dimensionar PHP-FPM e outros limites. Na homologação, meça RAM, swap, OOM, CPU, disco, latência e concorrência em repouso, sob carga e durante manutenção. Registre método, composição, carga e resultados por perfil. A medição inicial da base Lite foi feita na Fase 01. Na VM com 967,1 MiB de RAM visível, o consumo estimado médio foi 305,3 MiB em repouso e 306,0 MiB a 4 requisições locais por segundo, com picos de 305,5 e 307,0 MiB. O ensaio durou 30 segundos por condição e inclui apenas a pilha instalada até a fase 01. [Método e resultados](../reports/PHASE_01.md#medição-inicial-do-perfil-lite-na-vm-debian-13)
