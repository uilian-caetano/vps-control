# Entrega alpha para teste controlado — build 000070

A preparação desta entrega experimental é encerrada por decisão do mantenedor. A homologação real será feita na Etapa 2. Não é uma entrega estável nem integral. Use somente QA isolada, com dados fictícios e snapshot recuperável. O pacote não expõe o painel à internet (HTTPS em 127.0.0.1:18443). Para navegador remoto, use túnel SSH ou console seguro conforme o ambiente; HTTPS público e 2FA devem ser homologados antes de exposição. Não altere DNS de produção.

## Pacote

Obtenha o artefato vps-control-qa-* da suíte Testes da base da Fase 02 do commit revisado. O artefato contém tar.gz e SHA-256 e expira em 14 dias. SHA-256 não autentica origem. Confira commit e origem no GitHub, checksum, REVISION, BUILD e conteúdo antes de executar como root. Alternativa: gerar pacote em Debian 13 descartável conforme README. Não execute scripts remotos diretamente.

## Primeira inspeção, sem alterações

    bash install.sh --qa-status

Se existir painel anterior, use --doctor para diagnóstico e preserve os dados. O update atual mantém unidades existentes e não atualiza agente: NÃO use como migração completa. Se houver instalação parcial ou Lite antiga, preserve snapshot e inventário e utilize uma VM/VPS Debian 13 limpa separada para testar esta entrega. Não apague instalação anterior.

## Instalação limpa, somente com autorização e snapshot

Extraia o pacote em diretório privado, de propriedade root, sem escrita por grupo ou terceiros. Confira índices APT do Debian e capacidade. Execute:

    sudo bash install.sh --setup

O fluxo prepara a base após confirmação, mostra menu de análise e instalação, e solicita nova confirmação do plano. Escolha modo 2 para o teste essencial de 1 GB. Opcionais podem ser preparados mais tarde pela Central. Não escolha modo 5 sem margem. Finalize com:

    sudo bash install.sh --doctor

Confirme o acesso HTTPS local, senha administrativa e cadastro TOTP. Preserve as chaves de backup e MFA fora da VPS. Não exponha o painel sem validar controles e certificado. A instalação pode falhar: consulte logs e restaure snapshot quando necessário, sem repetir APT às cegas.

## Recursos implementados para testar

- Preflight, recomendação separada da instalação, modos essenciais/personalizados, diagnóstico e manutenção limitada.
- Login, TOTP, sessões e recuperação; dashboard, métricas e saúde.
- Central: preparação Python (venv), MariaDB, Redis e Certbot, sem ativação automática. Dependências fixas, análise de capacidade, confirmação TOTP e estado de revisão; pacotes instalados não significam serviço operacional.
- Inventário de sites, provisionamento PHP e Python preparado pelas CLIs, ativação Python pelo painel quando unidades previamente configuradas.
- Arquivos e SQLite: operações delimitadas via CLI e painel, backup consistente e restauração em banco novo; limite web 2 KiB. Backup local criptografado do painel.
- Atualização, reparação e rollback de código no mesmo esquema e conjunto de unidades gerenciadas.

## Funcionalidades ainda não implementadas integralmente

Não são simples pendências de validação: ativação/configuração de opcionais no painel; MySQL nativo e gerenciamento MariaDB/MySQL; editor SQL/CRUD; provisionamento e publicação completos PHP/Python pelo painel; integração DNS Cloudflare; firewall administrativo, RBAC por projeto, cron, migração, e-mail, Telegram, backups externos e atualização assinada. Atualização do agente e inclusão de unidades novas em instalação anterior também exigem desenvolvimento ou procedimento revisado. Não anuncie esses recursos como prontos.

## Homologação

Registre resultado de setup/doctor, login e TOTP, reinício e persistência de serviços, memória disponível, swap, pressão de memória, OOM, consumo em repouso e sob carga, permissões/isolamento, preparação de opcionais, aplicação de teste, backup e restauração, falhas e recuperação. Utilize apenas dados sintéticos. Não considere CI equivalente à validação real; nenhuma release estável sem os critérios de segurança e aceite.

## Autenticação operacional (build 264+)

O TOTP permanece no login/cadastro inicial do autenticador. Depois de autenticado, o administrador confirma as operações na própria sessão; CSRF, expiração, confirmação de plano e snapshot quando necessário são preservados. A exclusão de site exige digitar exatamente o domínio principal, sem outro código ou checkbox.

## Fluxo independente via GitHub (builds 168+)

A partir da build 168, em QA, a própria VPS verifica a CI e baixa o artefato de uma revisão exata do repositório; backup, validação e rollback de código ocorrem no servidor. No painel, **Sites → Atualizações → Buscar atualização aprovada**; busca não instala. Confira a **versão instalada**, selecione a build aprovada, marque a confirmação na sessão autenticada. Não use token de escrita. A credencial fine-grained de leitura é cadastrada diretamente no painel (Actions Read, Metadata Read, apenas o repositório), nunca no chat ou Git.

A partir da build 172, a opção **Ativar atualização automática** exige autorização expressa na sessão autenticada; somente QA, consulta a cada 15 minutos, evita operações concorrentes, verifica margem de disco e pausa diante de falha/interrupção. A instalação é feita pela própria VPS, não pelo navegador ou PC conectado. A opção Desativar também exige confirmação explícita. O modo manual permanece. Não habilitar em produção nem tratar um pacote aprovado como uma entrega estável.

O desenvolvimento pode ser realizado em checkout na nuvem, com publicação revisada na branch `feature/lite-qa`. Para acompanhar por celular/tablet, basta entrar no painel e conferir a versão instalada e a última verificação. A opção automática não concede SSH administrativo à nuvem; diagnósticos root ainda dependem de acesso autorizado ao servidor. Nunca copie a chave privada SSH para outro ambiente nem cole token/TOTP em chat. Se aparecer revisão necessária, preserve o estado e analise antes de reativar; não repita a mesma build às cegas.
