# Critérios de aceitação

Cada fase registra objetivo, escopo, dependências, riscos, critérios, testes, evidências, versão, build, commit e pendências. A homologação depende de evidência e aprovação do mantenedor.

## Fase 00

- Estrutura organizada, orientação bilíngue e documentação suficiente para retomar o trabalho.
- Versão e build registrados, Git local preparado e arquivos públicos auditados.
- Snapshot, rede e autenticação SSH validados ou com pendências explícitas. Inventário real fica em `.local/`.
- Licença confirmada pelo mantenedor e primeira publicação aprovada antes do envio.
- Aprovação da Fase 01 registrada antes da implementação.

## Primeira versão estável

Exija instalação, autenticação e TOTP validadas, testes de autorização e proteção de entradas, isolamento, firewall, bloqueios e recuperação de acesso. Valide DNS, TLS, tarefas locais e por URL, monitoramento, atualização assinada, rollback, backup externo e restauração real. Conclua migração piloto e medições de capacidade, documente resultados em VPS real e obtenha aprovação final. Vulnerabilidades altas ou críticas conhecidas impedem a release estável.
