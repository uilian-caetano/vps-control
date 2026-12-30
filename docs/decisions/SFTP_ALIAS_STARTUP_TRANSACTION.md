# Geração de partida do SFTP com nomes amigáveis

Contrato puro para futura integração no executor. Não habilita a função.

- Estado estável: associação canônica de identidades e nomes, igual ao
  registro principal. A configuração canônica em disco e o arquivo de
  credenciais devem corresponder byte a byte à projeção esperada; não
  aceitar uma mistura. O formato estável não é preso a uma revisão
  específica de código, para permitir atualizações compatíveis.
- Nome de conta concedida anteriormente permanece fixo. Só uma seleção
  explícita do site pode trocar um nome canônico por curto. Colisões com
  NSS ou outro site preservam identidades; não reutilizar o login de um
  site sem revogação. A rotação de credencial não implica troca de nome.
- Uma transação registra os dois estados e manifestos exatos, job,
  direção, revisão, boot id e identidade PID/start do executor que detém
  as travas de manutenção. A partida de candidato exige o journal
  preparing exacto, manifesto de stage staged e material canônico em
  disco exato. Rollback exige stage inverso, não apenas trocar uma flag.
- Se o processo controlador morreu, o reboot ocorreu ou a revisão
  mudou no meio da operação, negar partida candidata. A recuperação
  exige verificação administrativa explícita; não repetir concessão.
- O adapter root ainda deve implementar verificação real do proprietário
  das travas, root-private CAS dos registros, da revisão instalada, dos
  inodes/tipos no disco e das contas atuais, startup do daemon em
  namespace privado e prova de serviço antes do commit. Nenhuma senha
  ou hash bcrypt novo é salvo na intenção. Só o digest já usado na
  projeção canônica está presente. Não exportar a intenção para PHP.

## Implementação preparada na build 284

O arquivo privado único login-generations.json usa CAS e fsync para estado
confirmado/intenção; a prova observa os dois FLOCK nativos do executor
SFTP, cgroup, boot e PID/start. O código root de leitura valida manifesto
da release instalada e árvore exata, inventário/contas/credencial
canônica/arquivos e diário. A unidade candidata preserva a pré-validação
canônica e inicia um wrapper fixo sem argumentos, sem ExecReload. O
wrapper prova namespace distinto do PID 1 e unidade exacta, cria tmpfs
dentro do namespace depois de isolar propagação, projeta NSS mínimo e
credenciais somente leitura com flags, valida política por usuário e
executa OpenSSH. Teste descartável reutiliza contas e credenciais
sintéticas, substitui apenas o guard/material de fixture e chama o
código real de tmpfs/bind, testando chave, senha e diretório vazio no
host. A unidade real e o worker não são alterados na instalação desta
build. Falta integrar o coordenador de transição e a opção no painel;
a ativação exige duas releases compatíveis antes de permitir rollback
para versão com suporte. Nunca criar acesso externo automaticamente.
