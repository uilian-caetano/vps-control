# ADR 0007 · Login HTTPS e sessões no SQLite

**Estado** · Adotada na etapa 2 da Fase 02.

A etapa 3 acrescenta o desafio entre a senha e a sessão administrativa. [Decisão sobre TOTP e recuperação](0008-totp-and-admin-recovery.md)

O login só aceita credenciais quando o Nginx indica HTTPS pela conexão FastCGI local. A autenticação usa Argon2id e a mesma mensagem para usuário inexistente ou senha incorreta. Quando aplicável, o rehash ocorre na mesma transação que cria a sessão.

O navegador recebe um identificador aleatório por cookie `__Host-vps_control_session`, com `Secure`, `HttpOnly`, `SameSite=Strict` e caminho `/`. O SQLite guarda o SHA-256 do identificador, o token CSRF, a referência à conta e os prazos. A pré-sessão dura até 10 minutos. O login a consome e cria uma nova sessão com 20 minutos de inatividade e duração absoluta de oito horas. Logout e encerramento das demais sessões removem os registros correspondentes.

A decisão permite revogar sessões no servidor. Os prazos são iniciais e serão revistos na homologação. O ensaio usa um certificado temporário, confiado apenas pelo cliente de teste. MFA, recuperação e limitação de tentativas precedem a abertura do acesso administrativo fora do desenvolvimento.
