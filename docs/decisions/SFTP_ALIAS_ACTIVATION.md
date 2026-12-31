# Ativação planejada do nome curto SFTP

Evidência: 280 provou OpenSSH real, senha/chave e chroot no namespace
privado; 281 provou projeção mínima de identidades e grupos. A VPS ainda
usa nomes canônicos. Este plano não autoriza ativação externa.

## Fronteiras

- O registro principal v1/v2 mantém os nomes canônicos, UID/GID, método
  e digest de credencial atuais. A associação amigável é um registro
  separado, somente root, por geração do site e com nomes estáveis.
- Nenhum hash novo entra no histórico. O arquivo de senhas em disco
  continua canônico; o mapa amigável usa apenas hashes já comprovados,
  em memória e, se necessário, /run privado em tmpfs, com modo 0600.
  O PAM continua dedicado; identificadores de sistema e chaves/caminhos
  de chroot continuam canônicos. O daemon SSH administrativo não vê a
  projeção nem pode autenticar pelo alias.
- A unidade dedicada deve usar namespace de montagem privado, sem
  propagação compartilhada para PID 1. Provar identidade do namespace,
  cgroup, origem e destino exatos, bind somente leitura e flags
  nodev/nosuid/noexec para cada arquivo. Não montar nada no host.
- No início da unidade, reconstruir a projeção de um registro root
  comprovado e do inventário/contas atuais. Em transação em andamento,
  permitir apenas o candidato exacto vinculado a journal root e
  configuração canônica verificados; estado parcial ou deriva recusa
  execução. Após reinicialização, não repetir operação incompleta.
- Um wrapper de partida root restrito à unidade dedicada, sem
  argumentos livres, pode gerar os arquivos privados após isolamento
  systemd e executar sshd com caminho fixo, evitando duplicação de hash
  persistente. O worker atual não ganha CAP_SYS_ADMIN nem muda de
  namespace; apenas a unidade dedicada prova a própria fronteira.
- A operação de concessão/rotação/revogação preserva o protocolo
  atual: lock de manutenção, validação e ociosidade, parada, troca
  exata, início, prova completa, commit do registro e rollback
  comprovado. A recuperação da primeira concessão canônica existente
  não é migrada automaticamente. Nenhuma alteração no acesso real do
  usuário sem selecionar operação autorizada pelo painel.

## Testes antes da ativação

1. Rotas efetivas OpenSSH, getpwnam/getpwuid/initgroups, montagem
   privada, ausência de outros usuários e grupos e integridade do
   ambiente administrativo.
2. Senha e chave reais, upload/download UID/GID canônicos, negar
   shell, tunelamento, login de conta revogada e acesso cruzado.
3. Reinicializar daemon com projeção volátil reconstruída; negar
   execução diante de arquivo ausente, colisão ou registro parcial.
4. Troca de senha/chave, revogação e rollback, falha de partida e
   interrupção. Conferir que o único arquivo de hashes persistente
   original permanece protegido e nenhum segredo entra em logs.
