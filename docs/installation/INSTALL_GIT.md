# Instalar VPS Control via Git — guia para iniciantes

Entrega experimental QA; confira sempre VERSION, BUILD e REVISION do pacote da revisão aprovada. Use apenas Debian 13 de testes, a partir de 1 GB RAM (piso detectado 900 MiB) e espaço suficiente. Não utilize aplicações ou dados de produção. Tenha snapshot recuperável. Nenhuma alteração de DNS será realizada.

## 1. Conectar ao servidor

Acesse via SSH ou console do provedor. Os comandos são para Linux, não para PowerShell. Se ainda não entrou como root, execute `sudo -i` para abrir uma sessão administrativa. Clone em `/root`, que deve ser privado; não utilize checkout de outro usuário.

## 2. Baixar o projeto

    cd /root
    apt-get update
    apt-get install -y --no-install-recommends git ca-certificates
    git clone --branch feature/lite-qa --single-branch https://github.com/uilian-caetano/vps-control.git vps-control-qa
    cd vps-control-qa
    git log -1 --oneline
    cat VERSION BUILD

Confira o commit no GitHub e os resultados do CI desse commit. Para reproduzir uma versão revisada, use git checkout --detach COMMIT (substitua COMMIT pelo SHA verificado). Não execute código desconhecido como root.

## 3. Verificar a máquina

    bash install-from-git.sh --check

Este comando não instala nada. Se houver instalação anterior ou parcial, **não** prossiga para o setup. A inspeção comum também reconhece vestígios específicos do produto, como árvores de sites, arquivos de backup, contas, unidades e configurações de hospedagem, inclusive links quebrados. Nenhum deles é apagado. Use o diagnóstico:

    sudo bash install-from-git.sh --doctor

Preserve dados, configuração, snapshot e saída de diagnóstico. A atualização entre versões depende do manifesto, compatibilidade dos componentes e do procedimento QA; não tente reinstalar sobre a anterior. Uma instalação interrompida após preparar o agente exige revisão antes de usar o menu do mesmo pacote. Não confunda retomar a instalação do painel com repetir a preparação da base.

## 4. Instalar em Debian limpo

    sudo bash install-from-git.sh --install

Confirme PREPARAR somente após revisar a origem e criar snapshot. Confira o plano APT e digite SIM para instalar as ferramentas de empacotamento (inclui Composer e PHP CLI; permanecem no servidor). O script gera pacote privado em /var/backups, com SHA-256 e REVISION. Composer usa o lock do commit, com scripts e plugins desativados; o fluxo administrativo de empacotamento roda como root com configuração isolada. Em seguida o setup pede PREPARAR para a base, abre o menu e solicita INSTALAR para confirmar os componentes escolhidos.

Menu: 1 analisar; 2 instalação essencial automática; 3 instalação recomendada; 4 personalizada; 5 completa compatível; 0 sair. Para 1 GB, escolha 2. Se escolher análise e sair, execute o install.sh --install a partir do diretório do pacote indicado na tela, sem repetir a preparação APT.

Crie a senha administrativa quando solicitada. O usuário inicial é admin-vps. Não envie senha, QR Code TOTP ou códigos de recuperação a terceiros.

## 5. Acesso e diagnóstico

    sudo bash install-from-git.sh --doctor

O painel usa HTTPS local em 127.0.0.1:18443. No cliente SSH, configure encaminhamento local 18443 para 127.0.0.1:18443 no servidor, restrito ao loopback do computador. Mantenha SSH conectado e acesse https://127.0.0.1:18443/ no navegador. O certificado utiliza uma CA local: obtenha apenas /etc/vps-control-panel/tls/ca.crt pelo canal SSH verificado e confira sua origem antes de confiar nela. Nunca desative a validação TLS nem copie chaves privadas. Configure TOTP e preserve códigos de recuperação offline. Não abra 18443 no firewall ou proxy.

## 6. Em caso de erro

Se o setup recusar um vestígio de instalação, não remova arquivos, contas ou unidades para forçar o instalador. Preserve o snapshot e escolha instalação em VM descartável limpa ou diagnóstico/recuperação da instalação existente.

### Exemplos históricos (não são instruções para a build atual)

Se a build 000072 criou o administrador, publicou `/etc/vps-control-panel/release.json` e parou ao ativar `vps-control-backups.service`, não repita setup nem recrie o administrador. Após revisar e verificar o CI da build 000073, gere um novo pacote a partir do Git (script `installer/debian/package.sh` com Composer e configuração isolada) e use `bash install.sh --update` dentro do pacote extraído. A manutenção preserva dados e configurações e verifica a ativação do backup. Mantenha snapshot recuperável, não modifique a chave original e não desabilite o backup. Se o manifesto estiver ausente, interrompa e diagnostique.

Na build 000071, a preparação poderia recusar a atualização necessária de libsqlite3-0. A build 000072 permite somente essa atualização quando o plano inclui sqlite3 da mesma versão, após confirmação administrativa, sem liberar upgrades gerais. Se a tentativa anterior parou antes da instalação de agente ou painel, confira `dpkg --audit` e `bash install-from-git.sh --check`. Com dpkg íntegro e sem instalações parciais identificadas, atualize o checkout para o commit revisado, confira o CI e execute novamente o instalador; ele reaproveita as ferramentas APT instaladas e gera um novo pacote. Preserve os logs antigos.

Não repita a instalação sobre estado parcial. Anote a saída e o diretório privado de diagnóstico. Preserve snapshot e dados. Consulte [limites e escopo da entrega](QA_TRIAL.md). O instalador ainda não foi homologado integralmente em VPS real.
