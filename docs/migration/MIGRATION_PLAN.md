# Plano de migração

1. Inventarie domínio, dados, runtimes, bancos, e-mail e dependências da origem.
2. Gere backup verificável e escolha um formato suportado. Avalie SSH/SFTP, FTPS, ZIP, Git, exportações de bancos, backups cPanel e IMAP conforme o tipo de dado.
3. Recrie o ambiente isoladamente, importe e valide serviços com dados sanitizados ou acesso restrito.
4. Planeje sincronização final de dados mutáveis, janela operacional, aceite e retorno.
5. Altere DNS apenas após autorização, valide tráfego e monitore erros.
6. Registre evidências e preserve a origem durante a janela de retorno acordada.

Distinga recuperação de código, schema, dados e e-mail. Migração real depende de homologação, backup e aprovação.
