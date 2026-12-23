# ADR 0012 · QR Code no cadastro TOTP

Decisão adotada no build 000013. O formulário de cadastro desenha o QR em canvas no próprio navegador. O código local em src/resources/qrcode.js vem de qrcode-generator 2.0.4, dist/qrcode.js, com licença MIT incluída. A integração mantém a chave manual disponível quando o JavaScript está desativado.

A política de conteúdo do cadastro libera script e estilo por nonce e bloqueia conexões externas. A chave permanece na resposta HTTPS sem cache do desafio de cadastro e no autenticador do usuário. Não existe uma rota pública para obter o QR. Um fator já cadastrado continua exigindo o código. Uma chave exposta exige novo cadastro, com recuperação administrativa se já foi vinculada.

A atualização da VM da Fase 02 usa a versão original do arquivo de rotas como pré-condição e substitui apenas o formulário MFA, junto com a biblioteca local. O rollback restaura o formulário anterior sem modificar credenciais ou desfazer cadastros.
