# ADR 0013 · Disponibilidade local e validade TLS

Decisão adotada no build 000017 para a Etapa 4 da Fase 03.

O coletor de recursos aceita somente sockets Unix. Um processo separado sem root executa as sondas. A página administrativa lê SQLite em modo somente leitura após autenticação e mantém a atualização sem renovar o prazo de sessão.

A lista de destinos fica no código da implantação. O único destino permanente previsto é o painel HTTPS na porta 18443. O ensaio acrescenta HTTP e HTTPS em portas temporárias. A conexão usa IPv4 literal 127.0.0.1, GET /healthz, até dois segundos por alvo e resposta limitada a 8 KiB. Não há parâmetros de rede por CLI, redirecionamento, DNS, proxy, cookies ou envio de credenciais. HTTP 200 exige o corpo de saúde esperado. TLS exige a CA local e a identidade do IP. Falha de confiança não fornece uma data de validade confiável.

O timer proposto dispara uma vez por minuto. A unidade restringe a rede ao loopback IPv4 e não requer acesso ao banco de autenticação ou à chave MFA. O histórico usa diretório 0700 e SQLite 0600 próprio. A chave composta limita cada alvo a uma linha por minuto. A próxima escrita remove os minutos expirados e a consulta limita a janela mesmo se a coleta parar. A retenção é de 10.080 minutos por alvo.

O cartão exibe um único episódio de falha e a recuperação mais recente reconstruída do histórico, além da contagem de falhas na janela selecionada. Após 180 segundos sem nova leitura o estado é atrasado. O alerta de certificado começa a 30 dias e fica crítico a 7 dias, com dias arredondados para cima. O indicador descreve a última verificação válida. Alertas são locais. Não há inventário de domínios ou notificações externas.

A ativação permanente depende de autorização. Antes da troca, conferir hashes, salvar as versões atuais das páginas e validar a leitura sem root. Em falha, desativar apenas o timer novo, restaurar as páginas anteriores e preservar o histórico. Conferir HTTPS, coleta de recursos e autenticação após reversão.
