# Instalação

A abertura da Fase 01 entrega a verificação de pré-requisitos do instalador. A execução é destinada a uma máquina Debian 13 e pode ser feita como usuário comum, a partir da raiz de uma cópia revisada do repositório.

```sh
sh installer/debian/preflight.sh --inspect
sh installer/debian/preflight.sh --dry-run
```

- `--inspect` verifica Debian 13, arquitetura, CPU, RAM, swap, espaço e inodes na raiz, portas TCP 80 e 443, caminhos de instalações anteriores, DNS e pacotes já instalados.
- `--dry-run` inclui os candidatos dos pacotes base no índice APT local. O comando consulta o índice existente sem atualizá-lo. A lista cobre Nginx, PHP-FPM, extensão SQLite do PHP e Python. O utilitário de linha de comando SQLite é opcional. [Nginx](https://packages.debian.org/trixie/nginx), [PHP-FPM](https://packages.debian.org/trixie/php8.4-fpm), [PHP SQLite](https://packages.debian.org/trixie/php8.4-sqlite3), [Python](https://packages.debian.org/trixie/python3), [SQLite CLI](https://packages.debian.org/trixie/sqlite3)
- O retorno é `0` sem bloqueios detectados, `1` com bloqueios e `2` para argumentos inválidos.
- Os pisos provisórios do preflight Lite são 900 MiB de RAM visível, 2 GiB livres e ao menos 4096 inodes na raiz. O piso de RAM visível acomoda a memória reservada pelo sistema em uma VM de 1 GiB. Esses pisos serão revisados na homologação.
- As arquiteturas avaliadas pela checagem são `amd64` e `arm64`. A prioridade de validação em VM é `amd64`.
- O teste de DNS verifica resolução de nome. A disponibilidade real dos repositórios será verificada na entrega de instalação. Portas ocupadas e caminhos anteriores interrompem o preflight para revisão.

## Preparar a instalação do agente

Na raiz do repositório, execute como usuário comum. Use um nome de pasta ainda inexistente para a área de revisão.

```sh
python3 installer/debian/prepare_agent.py check
python3 installer/debian/prepare_agent.py stage ./agent-install-review
```

`check` inspeciona os destinos. `stage` executa a mesma inspeção e, se encontrar uma colisão com instalações anteriores, unidades, complementos ou contas de serviço, interrompe antes de gerar os arquivos. Para testes isolados, `--target-root RAIZ` deve preceder o subcomando e só muda a raiz da inspeção.

O comando de preparação gera o agente, as unidades do systemd, os arquivos `sysusers.d` e `tmpfiles.d` e o `manifest.json` com caminhos, modos e SHA-256. O comando recusa uma área de revisão existente e escreve apenas na nova pasta indicada.

## Instalar e validar no Debian 13

Revise a origem e a integridade da cópia do repositório antes de executar o instalador com sudo.

```sh
sudo /usr/bin/python3 -I -B installer/debian/manage_agent.py install
sudo /usr/bin/python3 -I -B installer/debian/manage_agent.py verify
```

`install` verifica colisões antes de aplicar arquivos e usa publicação exclusiva para evitar sobrescrita. A operação cria ou reutiliza, sob controle do registro, `vps-control-agent`, `vps-control-panel` e o grupo `vps-control-ipc`. O agente fica disponível sob demanda em `/run/vps-control/agent.sock`, com o socket habilitado para o boot. `verify` checa os arquivos registrados, o modo do socket, o UID do processo, o `ping` da conta do painel e a rejeição de outro UID.

Para validar a reversão e voltar ao estado instalado, execute o rollback e só reinstale após confirmar sua saída de sucesso:

```sh
sudo /usr/bin/python3 -I -B installer/debian/manage_agent.py rollback
sudo /usr/bin/python3 -I -B installer/debian/manage_agent.py install
sudo /usr/bin/python3 -I -B installer/debian/manage_agent.py verify
```

O rollback compara identidade e conteúdo dos arquivos gerenciados antes de removê-los. Ele preserva as contas de serviço sem login e o registro em `/var/lib/vps-control-agent-installer` para reutilização segura dos IDs. Se houver arquivos alterados, interrompe para revisão. Diretórios substituídos ou com conteúdo adicional são preservados. Se `/run/vps-control` tiver sido recriado no boot, o rollback pode preservar o diretório vazio por ter outra identidade no sistema de arquivos. Confira o estado desse diretório antes de reinstalar.

O instalador desta entrega usa o Python e o systemd do sistema, sem operações APT. [Decisão de arquitetura](../decisions/0005-agent-installation-rollback.md) · [Guia de SSH](../development/SSH_SETUP.md)

## Validar a base do painel e o primeiro administrador

A partir de uma cópia verificada do repositório em Debian 13, com Nginx, PHP-FPM 8.4, PDO SQLite, Python 3 e a conta `vps-control-panel` da Fase 01, execute no terminal:

```sh
sudo /usr/bin/python3 -I -B tests/integration/panel_base_smoke.py
```

O ensaio cria um site em loopback numa porta livre, um pool e um SQLite temporários. Quando o terminal pedir a senha do administrador de teste, digite uma frase de 15 a 128 caracteres e confirme. A senha é lida sem eco. A execução verifica a criação única, o hash e o bloqueio de outra tentativa. Ao final, compara os arquivos de configuração verificados e o estado dos serviços existentes e remove a área temporária.

O comando CLI para uma futura instalação controlada é `src/bin/create-first-admin.php`. Ele precisa rodar como `vps-control-panel`, em terminal interativo, com um caminho SQLite absoluto fora da raiz web, em diretório `0700` pertencente à conta do painel. O primeiro administrador é criado no mesmo commit SQLite que marca o bootstrap como concluído. [Escopo e riscos](../security/PHASE_02_PLAN.md)

## Validar login HTTPS e sessões

Em Debian 13, a partir de uma cópia revisada do repositório, execute o ensaio isolado:

```sh
sudo /usr/bin/python3 -I -B tests/integration/panel_base_smoke.py --auth
```

O ensaio requer OpenSSL, Nginx, PHP-FPM 8.4 com Sodium e PDO SQLite, Python, as contas da Fase 01 e as dependências PHP fixadas em `composer.lock`. Para preparar uma cópia revisada com Composer, execute `composer install --no-dev --no-plugins --no-scripts --no-interaction` antes do ensaio. O bloco offline fornecido ao mantenedor já inclui essas dependências. O ensaio gera um certificado temporário e o usa como confiança apenas no cliente de teste. A conta e a senha de ensaio são descartáveis. O site, o pool e o banco temporários ficam separados das configurações instaladas.

## Validar TOTP e recuperação administrativa

O mesmo ensaio `--auth` confere o cadastro TOTP, o acesso bloqueado até a confirmação do segundo fator, a rejeição de uso concorrente do mesmo código, a recuperação de uso único e a recuperação por terminal. Use `timedatectl show -p NTPSynchronized` para verificar a sincronização da VM. O cliente automatizado gera códigos de teste com o relógio da própria VM. A comparação com um autenticador externo depende de ambos os relógios estarem sincronizados.

### Preparação para uma futura ativação controlada

Com o site administrativo inativo, faça uma cópia consistente do SQLite. Use um diretório separado para a chave, com modo `0700` e dono `vps-control-panel`. O comando de preparação cria a chave com modo `0400`. Separe os backups da chave e do banco e configure `VPS_CONTROL_MFA_KEY` no pool dedicado. As duas migrações são reaplicáveis. A migração de MFA invalida os cookies da versão anterior e preserva o administrador existente.

```sh
sudo runuser -u vps-control-panel -- /usr/bin/php8.4 src/bin/migrate-sessions.php /caminho/privado/panel.sqlite3
sudo runuser -u vps-control-panel -- /usr/bin/php8.4 src/bin/prepare-mfa.php /caminho/privado/panel.sqlite3 /outro/diretorio/privado/mfa.key
sudo runuser -u vps-control-panel -- /usr/bin/php8.4 src/bin/auth-security.php migrate /caminho/privado/panel.sqlite3
```

Para recuperar uma conta, use a sessão SSH administrativa autorizada e um terminal interativo. O comando solicita e confirma uma senha diferente da atual sem eco. A operação encerra sessões e desafios existentes, remove o autenticador e revoga todos os códigos de recuperação. Faça o primeiro login após a recuperação pelo acesso administrativo restrito e confirme o novo autenticador.

```sh
sudo runuser --pty -u vps-control-panel -- /usr/bin/php8.4 src/bin/recover-admin.php /caminho/privado/panel.sqlite3 usuario
```

A rota administrativa exige HTTPS explícito do Nginx. A ativação permanente segue condicionada à validação do conjunto na VM. [Relatório da Fase 02](../reports/PHASE_02.md) · [Decisão sobre TOTP e recuperação](../decisions/0008-totp-and-admin-recovery.md)

## Validar limites de autenticação e retenção

O bloco offline da Etapa 4 inclui a migração, as dependências PHP e os testes. Em uma cópia revisada com as dependências instaladas, execute os mesmos testes com estes comandos:

```sh
/usr/bin/php8.4 tests/integration/test_auth_security.php
sudo /usr/bin/python3 -I -B tests/integration/panel_base_smoke.py --auth
```

O teste PHP usa relógio simulado para verificar os limites de senha e segundo fator, o limite global, a expiração e o corte da retenção. O ensaio HTTPS usa duas origens em loopback para concorrer pela mesma cota de conta, verifica o limite por origem e executa a limpeza em um SQLite descartável. Ele confere as unidades systemd em um diretório temporário. O ensaio mede o tempo do lote de logins, e a medição completa do perfil Lite segue separada.

### Retenção em uma instalação futura

A migração 004 preserva as sessões e o histórico de MFA. Use o modelo Nginx atualizado para passar `REMOTE_ADDR` a partir do endereço observado na conexão. Após uma implantação autorizada, renderize `vps-control-audit-prune.service` e `vps-control-audit-prune.timer` com os caminhos canônicos do código e do SQLite e instale as duas unidades sob os mesmos nomes. O timer executa a retenção de hora em hora quando habilitado. Para uma limpeza manual no banco da instalação, execute:

```sh
sudo runuser -u vps-control-panel -- /usr/bin/php8.4 src/bin/auth-security.php prune /caminho/privado/panel.sqlite3
```

A limpeza remove do SQLite ativo os eventos com mais de 30 dias. O ensaio offline usa esse comando apenas no banco temporário. [Decisão sobre limites e retenção](../decisions/0009-auth-limits-and-audit-retention.md)

## Medir a autenticação no perfil Lite

Use o bloco offline entregue para o MobaXterm. Em uma cópia revisada do projeto com dependências Composer instaladas, o comando equivalente é:

```sh
sudo /usr/bin/python3 -I -B tests/integration/panel_base_smoke.py --measure-lite
```

O ensaio usa Nginx e PHP-FPM temporários em HTTPS sobre loopback, com banco SQLite, certificado e contas sintéticos. Mantém o pool `ondemand` limitado a dois workers e os parâmetros Argon2id da aplicação. Depois que o pool entra em repouso, mede 30 segundos de base e 30 segundos sob carga. Dois clientes enviam senhas simultaneamente em sete rodadas, com intervalo de quatro segundos. Cada rodada verifica um login válido com TOTP e acesso à área administrativa e uma rejeição de senha com HTTP `401`.

O relatório mostra CPU, RAM estimada, swap e contadores de paginação e OOM da VM. Para os processos temporários, mostra PSS ou, quando o kernel restringe essa leitura, RSS somado. RSS pode contar páginas compartilhadas mais de uma vez. A latência inclui HTTPS em loopback e apresenta mediana, p95 e máximo amostrados. Registre o tamanho da amostra ao interpretar os percentis. A sessão de teste confere a preservação dos serviços e configurações instalados e descarta os arquivos temporários. [Relatório da Fase 02](../reports/PHASE_02.md)

## Ativar o painel DEV em loopback

O bloco offline de ativação contém código revisado e as dependências PHP fixadas. Na VM autorizada, execute o bloco pela sessão SSH existente e crie a senha de `admin-vps-dev` no terminal, sem eco. A instalação requer Debian 13, systemd, os pacotes da Fase 01 e as contas `vps-control-panel` e `www-data`. Valida a disponibilidade da porta `18443` e recusa destinos já ocupados. O código e os arquivos do painel ficam em `/opt/vps-control-panel` e `/etc/vps-control-panel`, e o SQLite privado fica em `/var/lib/vps-control-panel`. Instâncias dedicadas do Nginx e PHP-FPM e unidades próprias permitem ativação e rollback sem recarregar os serviços existentes.

O HTTPS escuta em `127.0.0.1:18443`. A instalação gera um certificado válido para `127.0.0.1` e `localhost`, com validade de até 365 dias. A chave de emissão da CA fica em diretório temporário durante a instalação. Para testar pelo navegador, transfira apenas `/etc/vps-control-panel/tls/ca.crt` pelo SFTP da sessão autorizada ou salve no Windows o PEM exibido por `cat /etc/vps-control-panel/tls/ca.crt`. Use a CA em um perfil separado do navegador dedicado ao teste. [Nginx · Configuração HTTPS](https://nginx.org/en/docs/http/configuring_https_servers.html)

Em um terminal **local** do MobaXterm, abra o túnel com os dados da sessão SSH existente. Use a verificação habitual da chave do host. O processo fica aberto enquanto o túnel estiver em uso. [MobaXterm · Documentação](https://mobaxterm.mobatek.net/documentation.html)

```sh
ssh -N -o ExitOnForwardFailure=yes -L 127.0.0.1:18443:127.0.0.1:18443 -p PORTA_SSH USUARIO_SSH@HOST_SSH
```

Em outro terminal local, `curl --cacert ./ca.crt https://127.0.0.1:18443/healthz` deve retornar `{"status":"ok"}`. No perfil separado do navegador, importe o certificado público da CA, acesse `https://127.0.0.1:18443/login` e confirme que a conexão é confiável. Cadastre o TOTP para `admin-vps-dev`, guarde os códigos de recuperação e verifique o acesso a `/admin` e o logout. Preserve a senha, a semente e os códigos de recuperação fora das evidências compartilhadas.

No Debian, confira o listener, as unidades e o próximo disparo do timer:

```sh
sudo /usr/bin/python3 -I -B /opt/vps-control-panel/installer/debian/install_panel_dev.py verify
sudo systemctl show vps-control-audit-prune.service -p Result -p ExecMainStatus
```

O instalador executa o serviço de limpeza uma vez e habilita o timer horário. Para ensaiar a desativação e a reativação do painel dedicado na VM de desenvolvimento, execute:

```sh
sudo /usr/bin/python3 -I -B /opt/vps-control-panel/installer/debian/install_panel_dev.py deactivate &&
sudo /usr/bin/python3 -I -B /opt/vps-control-panel/installer/debian/install_panel_dev.py reactivate
```

O rollback operacional desabilita e para o painel e o timer, preservando o banco, as chaves e os arquivos de configuração. A reativação usa os mesmos dados. Caso a preparação falhe antes do início da ativação, o instalador retira os destinos recém-criados. Caso a ativação falhe, o painel é desativado e os arquivos novos ficam disponíveis para diagnóstico. O instalador recusa sobrescrever esses destinos em uma nova execução.

### Diagnosticar a ativação do painel DEV

Após uma falha de prontidão do socket ou do listener, colete o journal e o estado das unidades pelo terminal Debian:

```sh
sudo journalctl -b --no-pager -n 80 \
  -u vps-control-panel-fpm.service -u vps-control-panel-web.service
systemctl show vps-control-audit-prune.timer \
  -p ActiveState -p UnitFileState -p LastTriggerUSec -p NextElapseUSecRealtime
sudo ss -ltn 'sport = :18443'
```

O journal orienta a correção antes de retomar a ativação com o banco já criado. Depois que `verify` confirmar o serviço dedicado, execute o túnel em um terminal local do MobaXterm. Substitua os três campos `PORTA_SSH`, `USUARIO_SSH` e `HOST_SSH` pelos dados da sessão SSH já configurada.

### Retomar a ativação após a falha do log do PHP-FPM

Para a instalação da revisão `6712dad` com `failed to open error_log (/proc/self/fd/2)` e saída `78/CONFIG`, execute o bloco offline de reparo no terminal Debian. Ele corrige a configuração do serviço dedicado, guarda a cópia anterior em `/etc/vps-control-panel/fpm.conf.before-log-fix` e reativa o painel e o timer com o banco já migrado. Para uma revisão que já contenha a correção, o comando equivalente a partir do projeto é:

```sh
sudo /usr/bin/python3 -I -B installer/debian/install_panel_dev.py repair-fpm-log
```

Depois de `RESULTADO: painel HTTPS em loopback e timer ativos`, confira as evidências do túnel e do acesso administrativo no navegador. O PHP-FPM dedicado grava em `/run/vps-control-panel-fpm/error.log` durante a execução, enquanto a auditoria administrativa mantém a retenção no SQLite.

### Confirmar o disparo do timer e testar o rollback

No terminal Debian, colete primeiro a evidência do timer. A reativação também executa a limpeza diretamente, então registre os horários antes do ensaio de rollback.

```sh
systemctl list-timers --all --no-pager vps-control-audit-prune.timer
systemctl show vps-control-audit-prune.timer -p LastTriggerUSec -p NextElapseUSecRealtime
sudo journalctl --no-pager -o short-iso -n 30 -u vps-control-audit-prune.service
```

Um horário na coluna `LAST` confirma que houve disparo automático. Confira no journal a execução bem-sucedida no horário indicado. O serviço de limpeza pode informar zero eventos expirados. Se `LAST` estiver vazio, aguarde o horário `NEXT` e faça a leitura novamente. [systemctl list-timers](https://www.freedesktop.org/software/systemd/man/latest/systemctl.html)

O ensaio abaixo interrompe por alguns instantes o painel DEV. Ele verifica o estado inicial, confirma a desativação do painel e do timer, reativa os dois e confere a identidade do arquivo SQLite. Se uma verificação falhar durante a interrupção, o bloco tenta reativar o painel antes de sair.

```sh
sudo -v && sudo /bin/bash -s <<'ROLLBACK_PANEL_DEV'
set -eu
panelctl=(/usr/bin/python3 -I -B /opt/vps-control-panel/installer/debian/install_panel_dev.py)
database=/var/lib/vps-control-panel/panel.sqlite3
"${panelctl[@]}" verify
before=$(stat -c '%d:%i' "$database")
trap '"${panelctl[@]}" reactivate' EXIT
"${panelctl[@]}" deactivate
for unit in vps-control-panel-web.service vps-control-panel-fpm.service vps-control-audit-prune.timer; do
    state=$(systemctl show -p ActiveState --value "$unit")
    printf '%s %s\n' "$unit" "$state"
    test "$state" = inactive
done
"${panelctl[@]}" reactivate
trap - EXIT
test "$(stat -c '%d:%i' "$database")" = "$before"
printf '%s\n' 'OK mesmo arquivo SQLite após o rollback.'
ROLLBACK_PANEL_DEV
```

Após a reativação, confirme `/admin` pelo túnel com a sessão existente ou refaça o login com TOTP se ela tiver expirado. Preserve os horários do timer, o resultado da limpeza e a saída do rollback no registro da fase.
