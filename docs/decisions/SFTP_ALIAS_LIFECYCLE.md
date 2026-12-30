# Ciclo operacional de login amigável SFTP

A próxima build liga a geração verificada à operação explícita de cadastro
ou troca de chave/senha. Se existir uma conta anterior de outro site,
o login dela não é renomeado. A atribuição fica vinculada ao UID/GID,
domínio e slug canônicos; colisões usam o nome canônico e a tabela mostra
o nome realmente confirmado pelo daemon. A revogação continua exclusiva
do site. Não se cria usuário Linux adicional.

A ativação exige release ativa e rollback compatíveis com o coordenador
(MINIMUM=285). Portanto a primeira instalação da 285 preserva o fluxo
canônico até uma segunda release compatível. Acesso externo permanece
fechado; serviço dedicado exclusivamente em loopback. Nenhuma credencial
real será modificada por atualização de código ou pelo CI.

## Transação

1. Provar os dois FLOCK nativos do worker, boot, PID/start, cgroup,
   release, inventário e configuração existente. Preservar o mapa
   anterior, gerar novo mapa somente para a seleção explícita.
2. Registrar intenção e manifesto exatos antes de parar daemon e mounts.
   Sem sessão ativa; trocar somente arquivos gerenciados, montar chroots
   conhecidos, iniciar o wrapper. O stage próprio já tem rollback de
   arquivos. A credencial bcrypt permanece única em disco canônico.
3. Wrapper root reconstrói o material em tmpfs privado sem swap, prova
   política por usuário, grava recibo opaco da geração (digest, boot,
   PID/start; nenhum segredo ou nome) e executa sshd. Worker restrito
   prova socket/cgroup/PID/start e recibo, sem CAP_SYS_ADMIN ou PTRACe.
4. Verificar daemon e SSH administrativo, confirmar registro canônico
   e geração com CAS. Publicar metadado apenas de login, método e
   fingerprint da chave pública.
5. Em falha, reverter somente se etapa forward exata ou origem intocada
   comprovada, com stage de rollback próprio. Em origem intocada
   comprovar ausência de stage ou rollback do stage e bytes originais;
   não inventar stage de candidato. Se o listener/processo, registro
   ou arquivos estão incertos, bloquear repetição e preservar dados.
   Exclusão de sites bloqueada enquanto houver essa intenção pendente.

## Homologação

Fixture real network-none usa as contas e DB sintéticos, manifesto
root de release exato, worker no cgroup verdadeiro com bounding set
restrito e FLOCKs reais, daemon real em porta 2222, chave/senha e uploads
isolados. Testa falha injetada após listener, restauração de senha e
geração anteriores, revogação e preservação de arquivos/SSH admin.
A ativação na VPS de usuário continuará dependendo do cadastro expresso,
e o nome real será mostrado somente após sucesso. A recuperação da
primeira concessão legada continua com o fluxo separado já existente.
