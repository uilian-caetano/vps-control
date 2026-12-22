# ADR 0009 · Limites de autenticação e retenção da auditoria

**Estado** · Adotada na Etapa 4 da Fase 02.

O painel contabiliza uma tentativa de senha, segundo fator ou substituição de códigos de recuperação depois da validação de CSRF e antes da verificação de credenciais. A reserva usa `BEGIN IMMEDIATE` no SQLite e libera a transação antes de executar Argon2id. Os contadores são compartilhados entre os workers e sobrevivem à reinicialização do PHP-FPM.

| Escopo | Limite em cinco minutos |
| --- | --- |
| Conta | 10 envios de senha e 10 envios de segundo fator em contadores independentes |
| Origem | 24 envios somados de senha e segundo fator |
| Painel | 80 envios somados de senha e segundo fator |
| Emissão de pré-sessões | 40 por origem e 160 no painel, em contadores próprios |

A janela de cada contador começa na primeira reserva admitida. Um envio admitido conta mesmo quando a credencial é válida. Ultrapassar qualquer limite retorna HTTP `429` com `Retry-After`, sem prorrogar a janela. O mesmo limite de senha vale para nomes existentes e inexistentes, com normalização igual ao cadastro. A recuperação via CLI permanece disponível se a autenticação web atingir os limites. O limite por conta pode causar indisponibilidade temporária em caso de abuso repetido. [OWASP · Autenticação](https://cheatsheetseries.owasp.org/cheatsheets/Authentication_Cheat_Sheet.html)

O Nginx passa o endereço observado na conexão por FastCGI. O painel usa o IPv4 ou o prefixo IPv6 `/64`, com tratamento equivalente para IPv4 mapeado em IPv6. Cabeçalhos de encaminhamento enviados pelo cliente são ignorados. Uma futura implantação com proxy precisa definir explicitamente os proxies confiáveis, pois clientes com um mesmo endereço de origem compartilham contador. As chaves de conta e origem são pseudonimizadas com uma chave derivada separada da usada para cifrar o TOTP. [Nginx · Parâmetros FastCGI](https://nginx.org/en/docs/http/ngx_http_fastcgi_module.html#fastcgi_param)

A auditoria guarda horário, evento, ID de conta quando conhecido e origem pseudonimizada quando disponível. Registra resultados de senha e MFA, recuperação, logout, revogação e o momento em que um limite é atingido. O registro do limite é feito uma vez ao atingir a cota em cada janela, para conter o volume de auditoria durante bloqueios. Senhas, cookies, sementes, códigos e endereços brutos ficam fora do registro de auditoria.

A CLI remove eventos com mais de 30 dias em lotes de até mil registros. O timer previsto executa a limpeza de hora em hora e recupera execuções perdidas. O prazo se aplica ao banco ativo. Cópias de segurança têm ciclo de retenção próprio. A migração leva os eventos de MFA existentes ao mesmo registro e preserva as sessões. [OWASP · Logging](https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html)
