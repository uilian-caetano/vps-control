# CDNS VPS Control — instalação e homologação QA

Esta entrega experimental está em desenvolvimento e homologação. Não é uma entrega estável nem integral. Use somente QA isolada, com dados fictícios e snapshot recuperável. O pacote não expõe o painel à internet (HTTPS em 127.0.0.1:18443). Para navegador remoto, use túnel SSH ou console seguro conforme o ambiente; HTTPS público e 2FA devem ser homologados antes de exposição. Não altere DNS de produção.

## Pacote

Obtenha o artefato vps-control-qa-* da suíte Testes da base da Fase 02 do commit revisado. O artefato contém tar.gz e SHA-256 e expira em 14 dias. SHA-256 não autentica origem. Confira commit e origem no GitHub, checksum, REVISION, BUILD e conteúdo antes de executar como root. Alternativa: gerar pacote em Debian 13 descartável conforme README. Não execute scripts remotos diretamente.

## Primeira inspeção, sem alterações

    bash install.sh --qa-status

Se existir painel anterior, use --doctor para diagnóstico e preserve os dados. Se restarem diretórios de sites/backups, contas do produto, unidades independentes, links quebrados ou configuração de hospedagem, a preparação limpa será recusada mesmo sem manifesto do painel. A instalação gerenciada utiliza o atualizador QA com revisão exata e rollback de código; não use o setup como migração completa. Se houver instalação parcial ou Lite antiga, preserve snapshot e inventário e utilize uma VM/VPS Debian 13 limpa separada para testar esta entrega. Não apague instalação anterior.

## Instalação limpa, somente com autorização e snapshot

Extraia o pacote em diretório privado, de propriedade root, sem escrita por grupo ou terceiros. Confira índices APT do Debian e capacidade. Execute:

    sudo bash install.sh --setup

O fluxo prepara a base após confirmação, mostra menu de análise e instalação, e solicita nova confirmação do plano. Escolha modo 2 para o teste essencial de 1 GB. Opcionais podem ser preparados mais tarde pela Central. Não escolha modo 5 sem margem. Finalize com:

    sudo bash install.sh --doctor

Confirme o acesso HTTPS local, senha administrativa e cadastro TOTP. Preserve as chaves de backup e MFA fora da VPS. Não exponha o painel sem validar controles e certificado. A instalação pode falhar: consulte logs e restaure snapshot quando necessário, sem repetir APT às cegas.

## Recursos disponíveis e limites atuais

A interface é distribuída por Visão geral, Sites, Domínios e DNS, Arquivos/SFTP, Bancos, Logs, Componentes, Backups, Segurança, Configurações e Atualizações. A disponibilidade de cada ação depende dos serviços e da capacidade detectada.

- **Perfil 1 GB:** use Essencial (modo 2), SQLite e um domínio principal; novos domínios, subdomínios e runtimes passam pela trava de memória real. MariaDB requer pelo menos 1800 MiB de RAM total. Não instale opcionais incompatíveis.
- **Painel:** login por senha e TOTP, sessão protegida, métricas e alertas. A instalação limpa inicia HTTPS administrativo em loopback. O acesso público de QA em 8443 que foi validado na VPS de testes é uma configuração separada; não é automaticamente exposto pelo instalador.
- **Sites:** contas, pastas e runtimes isolados; cadastro de PHP/HTML com publicação HTTP/TLS e zona Cloudflare configurada. Certificados dependem de DNS propagado e disponibilidade do ACME. Prefira tokens restritos por zona, cadastrados pelo painel. Python WSGI/ASGI requer preparar e homologar dependências antes do cadastro; não remover proteção se o plano APT for recusado.
- **Arquivos e bancos:** SQLite está disponível no perfil leve, com operações web limitadas. SFTP permite chave ou senha de pelo menos dez caracteres, inclusive nome curto quando as releases e o estado estiverem compatíveis, mas permanece restrito a loopback 127.0.0.1:2222 por padrão. A liberação externa temporária, com endereço/origem específicos e fechamento automático, foi homologada em QA real e não constitui acesso permanente; exige plano, snapshot/console e autorização específica. Não confundir com FTP sem criptografia nem SSH administrativo. MariaDB e Redis exigem homologação e capacidade própria.
- **Backups:** cópia diária criptografada do SQLite administrativo. Backup e restauração de sites PHP/SQLite aprovados em ambiente descartável, incluindo manutenção de site ativo, retomada e preservação dos originais. Na nova instalação é necessária preparação de armazenamento e criação de chave do site com snapshot/confirmação; não confundir plano de leitura com execução.
- **Logs:** registros PHP/Python privados, fora do conteúdo público; sites existentes podem precisar de ativação controlada. Não são auditoria universal de todas as consultas SQL, apenas erros que o runtime ou aplicação registram. A aba SFTP permite preparar as pastas privadas e gerar cópias de banco SQLite e logs somente para leitura, quando a conta SFTP já estiver autorizada. Veja o fluxo logo abaixo.
- **Segurança:** firewall possui diagnóstico real de leitura; bloqueio/desbloqueio de IPs foi testado em laboratório, mas a alteração real de regras e sua exposição na interface não estão homologadas. Não usar como firewall integral.

## Banco e logs privados por site (build 320+)

No site PHP, a pasta pública permanece `public/`; a aplicação pode guardar SQLite em `data/` e logs em `log/`, ambas irmãs de `public/` e fora da raiz HTTP. No painel **Sites → SFTP → Banco e logs privados**, selecione apenas o site autorizado e confirme **Preparar / atualizar cópias**. Em uma conta inicialmente vazia, o botão prepara os diretórios privados (0700), um `application.log` vazio (0600) e a projeção para download. Não cria automaticamente um banco SQLite.

No PHP, a partir do arquivo de entrada situado em `public/`, use caminhos como:

```php
umask(0077);
$pdo = new PDO('sqlite:' . __DIR__ . '/../data/app.sqlite3');
error_log('Evento da aplicação' . PHP_EOL, 3, __DIR__ . '/../log/application.log');
```

Use nomes simples e extensões `.sqlite3`, `.sqlite` ou `.db`. Para novos sistemas, prefira `app.sqlite3`: a consulta no painel (build 327+) e as cópias privadas SFTP reconhecem também `.sqlite` e `.db`, mas a criação, a cópia SQLite administrativa e a restauração por nome ainda usam apenas `.sqlite3`. O backup completo de site recusa arquivos SQLite sem a extensão canônica `.sqlite3` (inclusive bancos válidos `.db`/`.sqlite`); a build 328 prepara apenas a leitura e restauração compatível desses nomes (sem criar novos arquivos desse tipo). A produção de cópias com outras extensões exige que tanto a revisão ativa quanto a revisão de rollback suportem a recuperação; os arquivos antigos comuns não SQLite continuam válidos. Não renomeie banco em uso; planeje uma migração controlada quando preciso. O SQLite em uso continua na pasta real; não o edite pelo FileZilla. A transferência mostra `/private/data` e `/private/logs` com cópias somente leitura, atualizadas sob demanda, não um espelho ao vivo. Os registros admitidos são restritos ao próprio site e aos últimos 64 KiB por arquivo. O log de erros PHP pode exigir ativação controlada na aba Logs. **Retirar cópias** remove somente a área derivada; revogar SFTP também a retira, preservando originais.

A cópia SQLite para consulta usa a API de backup SQLite, não uma cópia bruta dos arquivos WAL/SHM. O backup completo do site tem uma fronteira diferente: exige ausência de escritores e de arquivos auxiliares SQLite; se houver WAL/SHM/journal residual, recusa em vez de ignorar transações. Para o fluxo de homologação, encerre a escrita da aplicação de forma controlada e confirme o checkpoint/fechamento antes de solicitar o backup; nunca apague esses arquivos manualmente. Os logs diagnósticos em `log/` são omitidos do arquivo de recuperação por projeto e preservados durante a restauração; para consulta use a cópia privada de logs.

O fluxo depende do worker SFTP previamente homologado e instalado; em uma instalação existente que ainda tenha o modelo antigo do worker, a build 319+ inclui uma correção administrativa estrita, não automática: apenas após homologação e aprovação, o instalador independente permite ajustar o UID padrão do worker. Não edite unidades systemd manualmente nem abra portas para contornar recusas.

## Retenção e agendamento de backups dos sites

O timer `vps-control-backups.timer` copia apenas o SQLite administrativo diariamente, com retenção de sete cópias. O timer `vps-control-site-backup-worker.timer` atende a fila de pedidos, não agenda backups dos sites. Cada backup de site continua uma operação explícita; site PHP ativo pode exigir pausa curta e autorização de manutenção.

Na listagem de backups (build 325+), as vagas restantes do histórico global contam todos os recibos de backup, inclusive os revertidos. No máximo 64 registros podem existir; o último registro autorizado continua acessível à consulta e à seleção de recuperação. Ao atingir o limite, novos backups ficam bloqueados até revisão de retenção, sem apagar automaticamente arquivos ou recibos. Espaço em disco, memória, chaves e os históricos independentes de verificação, restauração e pedidos ativos continuam sujeitos a outras travas.

**Proposta a homologar antes de ativar:** agendamento por site desabilitado por padrão, fuso local do servidor explicitado, seleção da janela e autorização de pausa, máximo de uma operação de backup por vez com as travas existentes, sem disparos acumulados quando o servidor estiver indisponível, registro de motivos de adiamento e alertas. Retenção por site deve preservar a última cópia autenticada e exigir prova de recuperação e cópia externa antes de qualquer descarte; recibos históricos precisam de política de arquivamento e recuperação separada. Não apagar ou mover manualmente recibos, arquivos cifrados ou chaves para liberar vagas. Destino externo ainda não implementado: aprovar um armazenamento específico, enviar somente arquivos cifrados com identidade de checksum verificável, manter chaves de recuperação separadamente em local autorizado, comprovar restauração num host descartável. Nenhuma conta, transmissão externa, cron de site ou eliminação automática será ativada nesta etapa.

## Ainda não disponível integralmente

Não trate como simples verificações manuais: exposição SFTP externa permanente ou política de uso regular, backup remoto/off-site, captura de aplicação Python ativa, administração integral de firewall, MySQL nativo, gerenciamento completo SQL, RBAC por projeto, Cron Jobs, migração, e-mail, Telegram e atualização com assinatura de release independente. A atualização QA já usa revisão exata GitHub, aprovação CI e verificação SHA-256; isso não é assinatura de origem própria. Não habilitar atualização QA em produção.

## Prova automatizada de instalação Essencial (build 322+)

O CI inclui uma segunda fixture Debian 13 iniciada por systemd (preparando somente o tmpfs /run do container para propagação interna de mounts de credenciais), sem rede no momento da instalação, com dependências APT da base previamente instaladas na imagem e serviços padrão mascarados. Ela empacota a revisão exata, executa `install.sh --setup` por PTY (modo Essencial, senha descartável), verifica o diagnóstico real do agente e do HTTPS local, a recusa de repetir setup e a persistência após reinício do container. A execução só é aceita em container descartável com a única interface loopback. Isso **não** homologa a instalação APT em uma VPS limpa do provedor nem substitui snapshot e teste real; as duas etapas são distintas. Nenhum serviço real é alterado pelo CI.

## Homologação

Registre resultado de setup/doctor, login e TOTP, reinício e persistência de serviços, memória disponível, swap, pressão de memória, OOM, consumo em repouso e sob carga, permissões/isolamento, preparação de opcionais, aplicação de teste, backup e restauração, falhas e recuperação. Utilize apenas dados sintéticos. Não considere CI equivalente à validação real; nenhuma release estável sem os critérios de segurança e aceite.

## Autenticação operacional (build 264+)

A retirada de site não é um apagamento definitivo: desativa a publicação, exige revogação SFTP e recursos opcionais quando aplicável, preserva a árvore em quarentena root e retém a identidade de conta aposentada. Recuperação de um site retirado exige revisão administrativa do recibo, da árvore, do inventário e dos backups; não recrie o mesmo identificador nem mova a quarentena manualmente.

O TOTP permanece no login/cadastro inicial do autenticador. Depois de autenticado, o administrador confirma as operações na própria sessão; CSRF, expiração, confirmação de plano e snapshot quando necessário são preservados. A exclusão de site exige digitar exatamente o domínio principal, sem outro código ou checkbox.

## Fluxo independente via GitHub (builds 168+)

A partir da build 168, em QA, a própria VPS verifica a CI e baixa o artefato de uma revisão exata do repositório; backup, validação e rollback de código ocorrem no servidor. No painel, **Sites → Atualizações → Buscar atualização aprovada**; busca não instala. Confira a **versão instalada**, selecione a build aprovada, marque a confirmação na sessão autenticada. Não use token de escrita. A credencial fine-grained de leitura é cadastrada diretamente no painel (Actions Read, Metadata Read, apenas o repositório), nunca no chat ou Git.

A partir da build 172, a opção **Ativar atualização automática** exige autorização expressa na sessão autenticada; somente QA, consulta a cada 15 minutos durante os testes ou em horário diário configurado em Brasília, evita operações concorrentes, verifica margem de disco e pausa diante de falha/interrupção. A instalação é feita pela própria VPS, não pelo navegador ou PC conectado. A opção Desativar também exige confirmação explícita. O modo manual permanece. Não habilitar em produção nem tratar um pacote aprovado como uma entrega estável.

O desenvolvimento pode ser realizado em checkout na nuvem, com publicação revisada na branch `feature/lite-qa`. Para acompanhar por celular/tablet, basta entrar no painel e conferir a versão instalada e a última verificação. A opção automática não concede SSH administrativo à nuvem; diagnósticos root ainda dependem de acesso autorizado ao servidor. Nunca copie a chave privada SSH para outro ambiente nem cole token/TOTP em chat. Se aparecer revisão necessária, preserve o estado e analise antes de reativar; não repita a mesma build às cegas.
