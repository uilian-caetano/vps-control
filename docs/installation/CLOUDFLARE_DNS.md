# Cloudflare: preparacao DNS limitada

O adaptador CLI exige conta root, site publico reservado, conta do site
verificada, inventario de IP publico aprovado e arquivos privados root:root
0600. A zona deve estar ativa. O token deve ter permissoes Zone Read e DNS
Edit **somente** para a zona escolhida, nunca a Global API Key. Nao envie
tokens por chat, nao coloque em Git, argumentos, variaveis do painel ou logs.

No painel autenticado, abra Sites > Cloudflare. Escolha somente um
site publico reservado, informe zona, Zone ID e token limitado, confirme na sessão autenticada (TOTP apenas no login a partir da build 264). O token e cifrado em memoria pelo PHP com a chave
publica root, trafega pelo socket/fila somente como envelope cifrado e
e decifrado pelo worker root por stdin. A chave privada e a credencial
ficam root 0600, sem acesso pelo PHP ou agente. O painel nao reexibe
o token. Esta configuracao consulta a zona e os nomes; nao altera DNS.
Credencial existente nao e sobrescrita. A criacao DNS continua separada.

Como alternativa de manutencao, em terminal root interativo, use o
configurador sem eco do token e sem
gravar segredo em argumentos ou historico:

    sudo python3 -I -B /opt/vps-control-panel/installer/debian/site_cloudflare_admin.py configure

Informe zona, ID da zona, nomes de sites reservados aprovados e o token
limitado. O configurador consulta a zona e os nomes antes de gravar, recusa
configuracao existente e solicita CONFIRMAR. Nenhum DNS e criado nessa etapa.

Arquivo /etc/vps-control-panel/cloudflare.json (exemplo inerte):

    {"zone_id":"ID_DA_ZONA","zone_name":"example.net","allowed_domains":["site.example.net"]}

Arquivo /etc/vps-control-panel/cloudflare.token: somente o token, obtido
por procedimento root local com entrada sem eco. O operador deve limitar
a allowlist a nomes novos e expressamente aprovados. Nao acrescente
dominios administrativos, e-mail ou sites de producao.

    sudo python3 -I -B installer/debian/site_cloudflare_admin.py plan SLUG
    sudo python3 -I -B installer/debian/site_cloudflare_admin.py create SLUG --confirm

O primeiro comando somente consulta; o segundo cria apenas A/AAAA
ausentes, DNS-only, para IPs aprovados no inventario. Conflitos e registros
existentes divergentes (inclusive proxied) exigem revisao manual.
Uma falha apos criacao pode deixar um registro criado: conferir a zona e
replanejar, nao repetir automaticamente. Nenhum registro e excluido.
A ativacao HTTP continua verificando DNS independentemente do provedor.
A interface inclui Configurar DNS na Cloudflare na area Sites; selecione uma conta publica reservada, confirme na sessão autenticada. A fila aciona apenas a CLI restrita. Antes do uso, configure os arquivos privados por root. A homologacao real ainda esta pendente.

Referencias:
- https://developers.cloudflare.com/api/dns/records/methods/list/
- https://developers.cloudflare.com/api/dns/records/methods/create/
- https://developers.cloudflare.com/api/zones/methods/get/
