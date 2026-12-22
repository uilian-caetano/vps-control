# Modelo inicial de ameaças

Ativos incluem identidades administrativas, segredos de integração, dados e configurações de hospedagem, backups, acesso SSH e a cadeia de atualização. As fronteiras principais separam navegador, aplicação web, agente por socket Unix, serviços e sites isolados, e integrações externas.

| Cenário | Controle proposto | Evidência futura |
| --- | --- | --- |
| Sessão administrativa comprometida | TOTP, sessões com limites, reautenticação e auditoria | Testes de autorização e expiração |
| Processo PHP comprometido | Cliente local autenticado, lista de operações, validação independente e privilégios mínimos | Testes do contrato do agente e isolamento |
| Acesso cruzado entre sites | Usuários e permissões separados, isolamento por serviço | Testes com contas e dados sintéticos |
| Arquivos ou URLs não confiáveis | Limites, validação de destino e redirecionamentos, staging e validação de caminhos de arquivos | Testes de rejeição e preservação do estado |
| Atualização adulterada | Manifesto verificável, SHA-256, assinatura, staging e recuperação | Verificação de pacote e rollback |
| Bloqueio administrativo | Validação prévia, acesso fora do painel, rollback automático quando aplicável | Exercício de recuperação |
| Perda ou adulteração de dados | Backups externos, acesso restrito e restauração verificada | Exercício de restauração |

Os controles acima são requisitos de projeto. Atualize o modelo com fronteiras, responsabilidades e riscos residuais à medida que a implementação avançar.
