# ADR 0010 · Histórico de métricas

Decisão adotada na Etapa 2. Para evitar contenção com a autenticação, o coletor grava em metrics.sqlite3 em diretório próprio 0700, arquivo 0600. A identidade da aplicação e a versão do esquema distinguem o histórico de outros bancos.

A chave primária é o minuto UTC. BEGIN IMMEDIATE serializa coleta, expiração e inserção. Conservamos o minuto atual e os 10.079 anteriores. A limpeza física depende da próxima escrita bem-sucedida. As consultas já limitam a janela quando a coleta para. Uma lacuna descarta o delta de CPU. Um relógio atrasado bloqueia gravações anteriores à última amostra.

Os modelos systemd pressupõem instalação futura do coletor e do SQL sob /opt/vps-control-panel. O ensaio usa apenas armazenamento temporário e uma unidade transitória.
