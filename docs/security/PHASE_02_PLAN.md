# Fase 02 · Autenticação e segurança fundamental

**Versão em desenvolvimento** 0.2.0 · **Situação** plano aprovado pelo mantenedor. [Relatório da primeira entrega](../reports/PHASE_02.md)

## Escopo e sequência

| Etapa | Entrega |
| --- | --- |
| 1. Base e primeiro administrador | Configurar um site Nginx e um pool PHP-FPM dedicados. Expor somente o diretório público. Manter SQLite, configurações e chaves fora da raiz web. Versionar migrações e testar restauração antes de aplicá-las a dados. Criar o administrador inicial por CLI local, com entrada de senha sem eco, registro atômico e cadastro público fechado. |
| 2. Login e sessões | Usar Argon2id com `password_hash`, `password_verify` e rehash quando aplicável, calibrado na VM Lite. Criar sessão autenticada no servidor, regenerar ID ao autenticar ou elevar privilégio, aplicar inatividade e duração máxima e invalidar sessões no logout e na recuperação de acesso. Cookies com `Secure`, `HttpOnly` e `SameSite`. |
| 3. TOTP e recuperação | Integrar uma biblioteca TOTP mantida, com relógio sincronizado, validação do código no cadastro e rejeição atômica de reutilização. Exigir segundo fator para obter sessão administrativa em produção. Proteger a semente com criptografia autenticada por biblioteca estabelecida e chave fora do banco. Emitir códigos de recuperação de uso único, armazenados como hashes e revogáveis. Preparar recuperação por CLI sob acesso SSH autorizado, com auditoria e revogação de sessões. |
| 4. Controles e validação | Negar acesso administrativo por padrão, proteger mudanças com CSRF, exigir autenticação recente nas ações sensíveis, tratar entradas e consultas com validação e PDO parametrizado e escapar saídas conforme o contexto. Limitar tentativas por conta e origem, com limites globais. Configurar cabeçalhos de segurança e auditar login, MFA, recuperação, logout e revogação com retenção definida. Testar HTTPS, proteção dos dados e consumo no Lite. |

A interface inicial cobre login, configuração e desafio do segundo fator, recuperação e gerenciamento das próprias sessões. Dashboard, cadastro público, provedores externos e ampliação das operações do agente ficam fora desta entrega. O agente mantém a separação de privilégios e a lista de operações já autorizadas.

## Riscos e medidas de controle

| Risco | Medida de controle e evidência |
| --- | --- |
| Configuração web expor banco, chaves ou endpoints administrativos | Raiz web restrita, pool dedicado, permissões mínimas e HTTPS confiável antes de usar credenciais reais. Validar acesso negado a arquivos privados e rotas sem sessão. |
| Roubo, fixação ou continuidade indevida de sessão | Cookies seguros, rotação do identificador, expiração no servidor, revogação e CSRF. Testar logout, troca de senha, recuperação de MFA e mudança de privilégio. |
| Tentativas automatizadas ou bloqueio do próprio administrador | Respostas genéricas, limitação por conta e origem, limites globais e recuperação independente. Validar rejeição sob concorrência e o tratamento de proxies autorizados. |
| Perda do segundo fator, relógio impreciso ou reutilização de código | Relógio sincronizado, janela limitada, registro atômico da etapa já aceita, códigos de recuperação de uso único e ensaio de recuperação via SSH. |
| Sobrecarga de 1 GB ou contenção no SQLite | Medir Argon2id e PHP-FPM em logins concorrentes, limitar processos e tentativas e testar escrita simultânea, recuperação e migração interrompida. |
| Segredos em logs, backups ou dependências | Mascarar entradas sensíveis, restringir chaves e backups, manter dependências revisadas e fixadas e testar restauração sem expor dados reais. O emissor HTTPS não confiável observado na VM deve ser diagnosticado antes de depender de downloads diretos dela. |

## Critérios de aceitação

- O bootstrap local funciona uma vez em banco novo e a migração e a restauração são verificadas com dados sintéticos.
- Uma conta válida só acessa rotas administrativas após os fatores exigidos. Os testes cobrem senha incorreta, limitação de tentativas, TOTP inválido ou reutilizado, recuperação, expiração, revogação e CSRF.
- Cookie e HTTPS funcionam no navegador com confiança do certificado validada. Banco, chaves, arquivos de configuração e logs ficam inacessíveis pela aplicação web.
- A recuperação do último administrador funciona em ensaio controlado, revoga as sessões anteriores e fica registrada sem gravar segredos.
- O teste em Debian 13 mede CPU, RAM, swap, latência e consumo sob logins concorrentes. Valores de custo, concorrência e expiração são registrados com a evidência da VM.
- Cada etapa tem revisão de código, testes reproduzíveis e relatório de evidências. A abertura de acesso administrativo depende da validação do conjunto.

[OWASP · Autenticação](https://cheatsheetseries.owasp.org/cheatsheets/Authentication_Cheat_Sheet.html) · [OWASP · Sessões](https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html) · [OWASP · MFA](https://cheatsheetseries.owasp.org/cheatsheets/Multifactor_Authentication_Cheat_Sheet.html) · [PHP · Password Hashing](https://www.php.net/manual/en/function.password-hash.php) · [RFC 6238 · TOTP](https://www.rfc-editor.org/rfc/rfc6238.html)
