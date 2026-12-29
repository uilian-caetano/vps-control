# Proxy HTTPS administrativo separado

O painel interno continua em 127.0.0.1:18443; nunca exponha essa porta.
Reserve 80/443 para hospedagem e validacao HTTP-01. Use um hostname
administrativo exclusivo (diferente do dominio dos sites), certificado
valido e uma porta administrativa HTTPS configuravel. A recomendacao e
8443; 2053, 2083, 2087 e 2096 tambem sao aceitas.

A porta distinta nao substitui HTTPS, senha, TOTP, controle de acesso IP,
firewall ou auditoria. O modo publico deve ser escolhido explicitamente;
preferir uma rede administrativa restrita. Nao delegue o dominio
administrativo a uma conta de hospedagem. O modelo preserva o TLS entre
Nginx e painel e recusa handshakes para SNI desconhecido.

Geracao de candidato, sem alteracao na maquina:

    python3 installer/debian/panel_public_proxy.py painel.example.net --port 8443 --allow-ip 203.0.113.10

Substitua dominio e IP pelos valores aprovados. A variante --allow-public
e destinada a QA controlada; nao e o padrao. O operador root precisa
confirmar certificado confiavel e Nginx ativo; testar disponibilidade da
porta e conflito de virtual host; salvar configuracao anterior; instalar
em sites-available/enable; executar nginx -t; recarregar e testar
login/TOTP pelo navegador externo antes de remover o listener antigo.
Em falha, restaurar somente a configuracao anterior e testar novamente.
Nao abrir porta de firewall automaticamente. Para um certificado Certbot
existente, utilize um webroot exclusivo, root 0755 (incluindo diretorios
.well-known/acme-challenge), e valide o candidato HTTP-01:

    python3 installer/debian/panel_public_proxy.py painel.example.net --allow-ip 203.0.113.10 --webroot /var/lib/vps-control-acme/panel-exemplo --reject-standard-port

A opcao de rejeicao na 443 e apenas para retirar o acesso administrativo
pelo hostname antigo e nao e um proxy; outros nomes continuam hospedados
em 443. Depois de instalar e testar o desafio, o root pode migrar a
renovacao existente com certbot reconfigure --cert-name e --webroot -w
com o caminho aprovado; nao editar manualmente a configuracao de renovacao.
Validar a renovacao a seco e o gancho de recarga do certificado antes de
retirar a rota antiga. Essa migracao foi validada em QA sem reemissao do
certificado ativo, com gancho especifico para a linhagem administrativa.
Integracao automatica geral e gancho generico ainda pendentes. O gerador
isolado nao publica DNS ou certificados.
Referencia Certbot: https://eff-certbot.readthedocs.io/en/stable/using.html

Cloudflare: 8443 e as demais portas HTTPS listadas acima sao permitidas
pelo proxy, mas regras WAF podem bloquea-las. Cloudflare Access nao suporta
portas na URL. Referencia: https://developers.cloudflare.com/fundamentals/reference/network-ports/
