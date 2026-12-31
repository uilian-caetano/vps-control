# Hospedagem HTTPS gerenciada
Apos criar a conta do site, configurar/apontar DNS A/AAAA aprovados e publicar
HTTP, selecione **Ativar SSL (HTTPS)**. Confirmacao na sessão autenticada é obrigatória (TOTP somente no login a partir da build 264).
O Certbot deve estar instalado e possuir conta ACME configurada; na primeira
instalacao, o operador root pode informar contato em
/etc/vps-control-panel/acme-contact.json, arquivo root:root 0600, formato
{"email":"admin@example.net"}. A operacao revalida DNS e conta isolada, cria
desafio HTTP-01 em diretorio root, emite certificado somente para os nomes
do site, testa cadeia, nomes SAN, chave e resposta PHP por HTTPS.

O vhost HTTP e preservado com a rota de desafio. A transacao usa diario TLS
separado, backup HTTP e rollback. Uma operacao interrompida exige revisao
root; nao repetir forca bruta, remover certificado ou editar os links Certbot.

Apos ativacao/adocao o sistema instala gancho root exclusivo de renovacao
em /etc/letsencrypt/renewal-hooks/deploy/90-vps-control-hosting. O gancho
ignora certificados externos ao painel; verifica inventario e certificado
antes da recarga Nginx e confirma HTTPS. Mantenha certbot.timer ativo.
A verificacao segura de renovacao de apenas uma linhagem (nao troca o
certificado ativo) pode ser executada por root:

    certbot renew --cert-name vps-control-SLUG --dry-run --run-deploy-hooks

A emissao real, adocao canonica e renovacao simulada do site QA passaram,
inclusive a recarga pelo gancho. A homologacao web/worker permanece pendente. Referencia Certbot:
https://eff-certbot.readthedocs.io/en/stable/using.html
