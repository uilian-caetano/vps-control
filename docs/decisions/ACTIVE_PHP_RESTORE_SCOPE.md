# Fronteira de restauração de site PHP publicado

O backup de site PHP ativo já foi homologado com pausa temporária, captura
isolada, renovação TLS preservada e retomada. A restauração reservada já
materializa cópia autenticada e troca diretórios por inodes sem sobrescrever
originais. Esta etapa combina as duas fronteiras: autorização explícita de
janela e snapshot, pausa 503 e dreno real, troca atômica de todos os escopos
em mesmo filesystem, validação com UID do site e retomada apenas após prova
da geração. Se a tentativa de retomada falhar e a fronteira continuar
exatamente em manutenção, é permitido reverter os escopos e recuperar a
publicação anterior. Estado incerto permanece em revisão, sem repetir a
troca ou expor um conjunto misto.

Unidade transitória dedicada usa cgroup sem swap/zswap, tmpfs privado
noswap/nodev/nosuid/noexec, mesmas capacidades já homologadas e
ReadWritePaths para uma única raiz de site validada mais diretórios de
publicação e armazenamento já autorizados no backup ativo. Outros sites,
certificados e diretórios Certbot somente leitura. Travas Certbot nativas
continuam no pai de hospedagem. O executor de troca recebe FDs de origem
e candidato, inodes exatos e funções independentes de prova de locks,
publicação e cgroup; não aceita caminhos/commands do usuário.

Fixture descartável: reutiliza o site PHP ativo sintético do CI e apenas
material artificial preparado em uma pasta root privada. O pai possui
locks Certbot reais, o filho usa a unidade/cgroup e mounts de restauração
ativa, comprova outro site somente leitura, realiza manutenção HTTP 503,
drenagem, trocas de public/data, verificação do conteúdo e SQLite pelo UID
do site, força recusa de retomada após troca confirmada e prova inversão,
depois conclui nova restauração e confirma resposta PHP pelo pai. Nenhuma
instalação ou arquivo real do usuário é alterado.

**Limites desta etapa**: não conecta a fila/rota nem materializa a cópia
autenticada na operação ativa. O futuro adaptador root deve vincular o
plano à cópia, hash/id, fingerprint e inodes anteriores; pausar antes da
materialização que usa UID de site, prover scope proof e limpeza do
tmpfs, vincular o diário de troca à autorização, e implementar recuperação
do pai após saída inesperada sem publicar escopos mistos. Não confundir a
prova com liberação da restauração ativa ao usuário.
