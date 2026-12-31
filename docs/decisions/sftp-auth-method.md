# SFTP: método de autenticação por site (proposta, 29/12/2026)

O mantenedor solicitou escolher **senha ou chave SSH** para cada domínio ou subdomínio. Chave Ed25519 continua recomendada e o padrão; senha é alternativa explícita, não um recurso habilitado globalmente.

## Fronteira de confiança

* Não adicionar senha Linux ao usuário de hospedagem. Preservar a senha de sistema bloqueada, o shell nologin, o daemon administrativo e seu PAM original.
* Avaliar PAM dedicado ao daemon SFTP isolado: Debian 13 disponibiliza `libpam-pwdfile`, e OpenSSH expõe `PAMServiceName` e regras `Match User` para políticas por usuário. Testar no OpenSSH real da QA antes de instalar qualquer regra. A lista de usuários é exclusivamente a projeção do inventário root.
* Para a modalidade senha, exigir somente senha; para chave, somente chave. Não permitir o simultâneo nem fallback para credencial antiga. Sem terminal, forwarding, aliases de identidade, chroot compartilhado, senha vazia ou root.
* Usar hash de senha forte e compatibilidade PAM demonstrada em laboratório. Candidato: bcrypt com custo adequado, senha de 16–64 bytes e recomendação de senha aleatória. Evitar truncamento e reutilização. Não escrever senha em argumento de processo, disco, fila ou log; cifrar o hash em trânsito entre PHP e o executor root com chave RSA de ingresso exclusiva; registro root privado. Nunca registrar hash ou segredo na projeção de status.
* Exigir TOTP no cadastro, troca de modalidade, rotação e revogação. Revogar a credencial anterior em transação, testar rollback e verificar inventário e manifesto da conta; impedir remoção de site com acesso ativo.
* Projeto de defesa contra tentativas: limite por conexão, origem e concorrência, atraso PAM e penalidades OpenSSH, testar falhas e sucessos sem penalizar o SSH administrativo. Sem abrir porta externa antes de homologação e autorização específica.

## Critérios de aceite

Ensaio QA com identidade de chave e de senha, login e upload corretos; autenticação de modalidade errada, senha errada, chave errada, acesso cruzado, shell/forwarding e acesso ao SSH administrativo negados. Testar troca senha→chave e chave→senha, revogação e isolamento durante rollback. Não modificar configuração administrativa, firewall ou senhas de usuários reais durante o ensaio. Medir custo de autenticação e impacto na VPS Lite.

Referências primárias:
* [OpenSSH sshd_config, Debian trixie](https://manpages.debian.org/trixie/openssh-server/sshd_config.5.en.html)
* [Pacote Debian libpam-pwdfile](https://packages.debian.org/trixie/libpam-pwdfile)

Status: decisão de escopo e pesquisa inicial, ainda não implementado ou habilitado.
