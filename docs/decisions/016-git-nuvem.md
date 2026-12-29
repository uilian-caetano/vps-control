# Continuidade do painel pela nuvem/Git (29/12/2026)

Uilian quer evoluir pelo tablet/celular sem depender do PC. Apos as tarefas da versao atual: repositorio GitHub privado como fonte de verdade, branch QA protegida, CI Debian e artefato vinculado ao SHA e checksums, ambiente cloud autorizado para checkout e desenvolvimento. Nao copiar chave SSH privada do PC nem inserir segredos em Git. Para deploy QA independente, preferir mecanismo de release autenticado, identidade exclusiva de escopo minimo e auditoria, allowlist de branch/artefato, backup e rollback, sem acesso root interativo de CI; validar pipeline em ambiente isolado antes de habilitar. Produção exige revisão, aprovação e teste de restauração. Evitar serviços pagos; qualquer nova credencial/acesso real depende de aprovação explícita. Documentar como retomar do celular/tablet.

## Homologação do checkout cloud — 29/12/2026, 14:11

Clone privado na nuvem da branch `feature/lite-qa`, HEAD 1840c8b6ec800c75b754ca8bb6094f5a4f5e7f9e (build 152), Git read autenticado. Testes Python da remoção e worker executados no Linux cloud. O Git CLI permite leitura, mas o push direto solicita autenticação; utilizar conector GitHub já autorizado para criar blobs/árvore/commit e avançar a branch somente fast-forward, com comparação da revisão anterior. O checkout cloud pode buscar a revisão resultante e continuar sem o Windows. Não configurar credenciais pessoais em texto ou copiar chaves. PHP integral e Debian são validados no CI.

### Rotina de edição
1. Atualizar o checkout a partir da branch QA; conferir HEAD e alterações locais.
2. Alterar e testar; incrementar BUILD; rever arquivos e diff (não enviar .local, chaves, tokens, bancos ou backups).
3. Publicar pelo conector GitHub com base no HEAD anterior, sem force; confirmar SHA remoto e atualizar o checkout.
4. Aguardar todos os testes PR/push do SHA exato. A VPS de teste ainda requer identidade própria e mecanismo de deploy controlado; não alegar deploy independente até validar esse fluxo. Nenhum merge main nem produção.
