# ADR 0011 · Dashboard e alertas locais

Decisão adotada na Etapa 3. O painel consulta o SQLite de métricas em modo somente leitura após autenticação completa. O acesso interativo usa a sessão existente. A consulta automática a cada minuto verifica a validade da sessão sem renovar o prazo de inatividade.

Os gráficos SVG usam o pico por intervalo de 1, 10 ou 60 minutos. Assim, cada série tem no máximo 60, 144 ou 168 pontos. Intervalos vazios interrompem a linha. Os alertas são reconstruídos a partir de até 10.080 linhas, independentemente do período exibido. Isso evita um novo escritor e limita a memória de processamento, com custo de leitura a medir no perfil Lite.

Um episódio de disco inicia com uso de pelo menos 90% e termina abaixo de 85%. A coleta entra em atraso aos 180 segundos. O painel mostra apenas um estado por condição e a recuperação mais recente dentro do histórico disponível. A expiração das amostras limita a reconstrução dos episódios. Não há envio externo de notificações.
