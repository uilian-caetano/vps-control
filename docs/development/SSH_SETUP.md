# SSH no ambiente de desenvolvimento

1. Verifique a VM e a regra NAT que encaminha uma porta local do host à porta SSH do convidado. Restrinja o encaminhamento à interface local para desenvolvimento.
2. Confirme a impressão digital da chave do host por uma fonte independente. Por exemplo, consulte pela console Debian com `ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub` e compare com o que o cliente apresenta usando o mesmo tipo de chave.
3. Use um cliente compatível com a identidade autorizada. Mantenha a identidade privada em armazenamento protegido. Uma identidade PPK requer um cliente compatível ou uma exportação autorizada para OpenSSH fora do repositório.
4. Depois de registrar a chave do host verificada, conecte com `ssh -o StrictHostKeyChecking=yes -p PORTA USUARIO@HOST`, usando a identidade autorizada no agente ou o argumento `-i` com seu caminho privado.
5. Para inventário, consulte identificação da distribuição, arquitetura, CPU, RAM, swap, disco, interfaces, fuso, estado do SSH e resolução DNS. Use a console ou sessão interativa confiável quando for necessário verificar sudo, sem compartilhar a senha.

A resposta TCP demonstra alcance da porta encaminhada. Registre autenticação, identidade do host e inventário como verificações distintas.
