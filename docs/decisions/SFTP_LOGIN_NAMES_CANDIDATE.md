# Candidato: nome curto no SFTP

Solicitação: usar o nome do site como login (ex.: caetano), sem alterar
identidade Unix existente, propriedade de arquivos, PHP ou Python.

**Estado:** proposta pura e seis testes unitários; nenhum acesso real alterado.
A interface ainda deve mostrar apenas o usuário canônico funcional.

## Fronteira de segurança

O OpenSSH consulta a identidade NSS antes de autenticar; trocar somente o
rótulo da interface ou o nome na base PAM não entrega um novo login. Não
criar segundo UID, conta duplicada no /etc/passwd do host, nem renomear a
conta existente. O acesso administrativo permanece inalterado. A proposta
usa o primeiro rótulo do domínio quando compatível e livre. Colisões com
contas do host, nomes reservados, dois domínios homônimos ou nomes inválidos
preservam o login canônico; o login já emitido não muda silenciosamente.

Candidato a validar: namespace de montagem exclusivo da unidade SFTP,
projeção de identidades NSS limitada ao próprio daemon, uma identidade por
UID/GID; substituição, e não duplicação, do nome canônico no namespace.
Fixar os caminhos canônicos das chaves e do chroot por regra individual
(nome amigável não entra em caminhos). A política PAM dedicada deve
autenticar pelo nome curto exatamente, sem depender de hashes de senha Unix
nem ampliar o acesso SSH administrativo. Não materializar projeção do shadow
real nem transportar segredos, não aceitar um sucesso apenas de sshd -T.

## Pré-condições para habilitação

- Inventário root e UID/GID exatos; NSS completo e fonte suportada, recusa
  se não for possível provar ausência de colisão, alteração inesperada de
  conta ou grupo suplementar.
- Projeção versionada por geração, preparada e validada antes do swap,
  atrelada às credenciais e montagens, root-only; sem credencial em logs.
- Fixture Debian 13 descartável/systemd com dois sites e SSH administrativo
  independente. Provar getpwnam/getpwuid e initgroups no namespace,
  upload real por senha e chave, ownership UID/GID canônico, chroot,
  exclusão de acesso cruzado, negação de shell/túnel, revogação,
  reinício e rollback, nome conflitante e mudança de conta host.
- Comparar política e identidade do SSH administrativo antes/depois;
  bind mounts e NSS restritos ao daemon, sem alterar os arquivos host.
- Autenticação bem-sucedida e falha verificadas do lado do protocolo, sem
  relaxar isolamento. Portas externas permanecem fechadas até autorização.
- Estado parcial/revisão exige recuperação exata sem replay automático.
