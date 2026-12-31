# Publicacao e remocao simplificadas (29/12/2026)

O mantenedor solicitou um cadastro simples de dominio/subdominio com publicacao automatica. Cada endereco criado como novo site recebe UID e pasta exclusiva `/srv/vps-control/sites/<slug>/public`; dados privados ficam em `/srv/vps-control/sites/<slug>/data`. Alias explicitamente identificado compartilha a hospedagem original, nunca e confundido com novo site independente.

## Fluxo

1. Confirmacao unica e TOTP no cadastro ou nova tentativa. Salvar inventario e enfileirar uma operacao vinculada ao ID, instante de criacao, slug e conjunto exato de nomes. Sem comandos ou caminhos livres.
2. Reservar conta e estrutura privada; para teste local encerrar sem DNS/SSL.
3. Verificar DNS independente; para nome cadastrado na zona Cloudflare autorizada, criar somente A/AAAA ausentes com IP aprovado. Token por zona, nao por subdominio; configuracao legada de allowlist nao ganha permissao ampla automaticamente. Nao substituir registros existentes.
4. Publicar HTTP e verificar nonce independente; emitir/adotar TLS, verificar certificado e HTTPS. Renovacao automatica pelo timer Certbot e gancho restrito a linhagem. Estado por site: preparando, DNS, publicando, SSL, concluido ou falha da etapa. Repetir somente etapa incompleta e validada, nunca repetir mutacao inconclusiva.
5. Na lista mostrar pasta, status SSL e somente uma acao Tentar novamente para falha. Remover secao manual Preparar e publicar apos integracao real. Cadastro que falhe ao enfileirar deve informar rascunho e oferecer tentativa.

## Remocao

Exclusao e operacao distinta, TOTP e confirmacao digitada do dominio exato, com informacao de arquivos/bancos/aliases incluidos. Verificar inventario, UID, journal, arquivos Nginx/FPM/Python e linhagem exclusivos; desativar somente recursos pertencentes ao site, testar configuracoes e preservar os demais. Mover pasta para quarentena/backup privado seguro antes de remover definitivamente mediante politica explicita. Nao reutilizar UID; nao seguir symlinks ou montar arquivos externos. DNS: remover somente registros comprovadamente criados pelo painel, com ID e valor iguais registrados no journal; registros preexistentes e aliases nao selecionados permanecem. Certificado/renovacao somente da linhagem do site. Concluir inventario apos verificacao; falha conserva estado/recuperacao. Nenhuma exclusao real foi autorizada para os sites QA atuais.
