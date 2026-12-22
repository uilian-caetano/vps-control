# Plano de testes

| Entrega | Verificação | Evidência |
| --- | --- | --- |
| Fase 00 | Estrutura, links locais, versão e build, proteção de dados privados, estado Git | Saída de comandos e relatório sanitizado |
| Instalador | Pré-requisitos, dry-run, segunda execução, interrupção e recuperação | Execuções em VM Debian 13 descartável |
| PHP e agente | Unidade, integração, contrato de socket, identidade do cliente e limites | Casos automatizados com entradas controladas |
| Segurança | Autorização, validação, isolamento, proteção de sessões, auditoria e preservação de acesso | Resultados em ambiente próprio autorizado |
| Operação | Backup externo, restauração efetiva, atualização, rollback e migração | Comparação de dados e serviços antes e depois |
| Capacidade | Repouso, concorrência, retenção, memória, latência, disco e swap | Medições por perfil |

Avalie PHPUnit, pytest, análise estática, Gitleaks, auditoria de dependências e ShellCheck à medida que houver código relevante. Execute suítes completas antes de releases e bloqueie a versão estável diante de falhas críticas ou vulnerabilidades altas ou críticas conhecidas. Automações de CI devem acompanhar verificações reais.
