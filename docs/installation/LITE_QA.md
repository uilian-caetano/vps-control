> Histórico da prévia 000005. Os comandos de instalação abaixo foram substituídos. Use apenas bash install.sh --check nesta entrega.

# VPS Control Lite — preview QA

Build 000005 / 0.2.0-alpha.1. Somente Debian 13 limpo, com systemd, 1 GB RAM e disco de 40 GB (preflight exige 900 MiB visíveis e 2 GiB livres). Não é uma release estável e não foi homologada em VPS real.

## Instalação

Use uma VPS exclusiva de QA e snapshot/backup prévio. Revise o commit e os scripts antes de executar como root. Não use em servidor já hospedando aplicações. APT e acesso HTTPS ao GitHub precisam funcionar normalmente; não desative validação TLS.

Na raiz da cópia revisada:

```sh
bash install.sh --check
sudo bash install.sh --install
sudo bash install.sh --doctor
```

O instalador pede confirmação e senha local para o usuário admin (não envie a senha por chat). Instala pacotes oficiais Nginx, PHP 8.4/PDO SQLite, Python e ferramentas auxiliares, reutiliza o instalador do agente e cria unidades dedicadas. As unidades padrão nginx.service e php8.4-fpm.service ficam mascaradas intencionalmente para evitar que configurações de fábrica exponham portas públicas. Uma política temporária impede que o APT inicie daemons durante a instalação. O instalador recusa política, pacotes ou caminhos preexistentes. Não altera DNS, SSH ou firewall. Não cria swap automaticamente. Em caso de falha parcial, não repita a instalação: preserve a saída e revise o estado; as máscaras podem permanecer. Não há rollback integrado da pilha web/APT nesta build.

## Acesso pelo tablet

Configure encaminhamento SSH local no cliente do tablet: porta local 8080, destino 127.0.0.1, porta remota 8080. O encaminhamento deve escutar exclusivamente em loopback do tablet. Mantenha a sessão conectada e acesse http://127.0.0.1:8080/ no navegador. Use admin e a senha escolhida. Em um cliente com terminal OpenSSH, o equivalente é:

```sh
ssh -N -L 127.0.0.1:8080:127.0.0.1:8080 USUARIO@IP_DA_VPS
```

O transporte entre tablet e VPS é criptografado pelo SSH. O painel usa HTTP Basic Auth dentro do túnel, com hash bcrypt; não é login completo com sessão, logout ou TOTP. Não exponha este HTTP por proxy ou firewall. Não configure o domínio público nesta build. Feche o túnel ao terminar.

## Diagnóstico

```sh
sudo bash install.sh --doctor
sudo journalctl -u vps-control-lite-web -u vps-control-lite-php -n 50 --no-pager
free -h
df -h /
```

O doctor verifica unidades, configuração, agente, HTTP 401 sem credenciais, porta loopback e recursos. Valide também o acesso autenticado no navegador. Envie apenas saídas sanitizadas, nunca senhas ou chaves.

## Escopo e limitações

Dashboard atualiza a cada 30 s, coleta CPU, RAM disponível, swap, disco raiz, load, uptime, PHP, PDO SQLite e ping do agente. PHP roda com pool dedicado, no máximo dois processos sob demanda. SQLite está disponível, mas não há banco persistente de métricas nesta build. Não há administração de sites, certificados, cron, firewall, backups ou atualização automática. O painel é somente leitura. TOTP, login completo e HTTPS público ficam pendentes. Não há medição real do consumo desta build até execução na VPS.

`sudo bash install.sh --stop` para desabilitar e parar apenas as unidades web/PHP do painel. Preserva dados, pacotes, máscaras e agente. A desinstalação completa ainda não está implementada.
