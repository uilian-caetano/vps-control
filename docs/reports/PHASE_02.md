# Fase 02 · Base do painel e primeiro administrador

**Versão em desenvolvimento** 0.2.0 · **Build** 000005

O mantenedor aprovou o [plano de autenticação e segurança](../security/PHASE_02_PLAN.md). Nesta entrega, o site em loopback encaminha apenas `/healthz` ao pool PHP-FPM dedicado, com a identidade Unix `vps-control-panel`. A raiz web é `src/public`. As definições do site e do pool são modelos para ativação em ambiente isolado.

O utilitário CLI usa um terminal interativo para ler e confirmar a senha sem eco. O SQLite fica em um diretório privado. Um `BEGIN IMMEDIATE` serializa a migração, a inserção do primeiro administrador e o registro que fecha o bootstrap. A presença desse registro impede repetir a criação mesmo se a linha do administrador for removida.

A senha é armazenada com Argon2id. O custo de partida nesta entrega é 19 MiB, duas iterações e uma thread. O custo e a concorrência de login serão medidos no perfil Lite antes da abertura de uma rota de autenticação. [Armazenamento de senhas OWASP](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html) · [Transações SQLite](https://www.sqlite.org/lang_transaction.html)

## Verificações

Os testes de migração, concorrência entre dois processos, reabertura de uma cópia restaurada e preservação de banco existente passaram no Windows e no Debian 13 do CI. O ensaio em Debian 13 executou Nginx e PHP-FPM reais, obteve HTTP 200 na rota de saúde, confirmou o UID do pool dedicado e conferiu que POST e caminhos privados não ficaram expostos. Em um PTY descartável, criou uma conta de teste com senha sem eco, verificou o hash Argon2id e observou que uma segunda execução foi recusada. [GitHub Actions](https://github.com/uilian-caetano/vps-control/actions/runs/51142186974)

### Ensaio na VM Debian 13

O mantenedor executou o bloco no MobaXterm. A conferência SHA-256 dos arquivos de validação passou e Nginx e PHP-FPM aprovaram as configurações temporárias.

| Verificação | Resultado |
| --- | --- |
| Site e pool dedicado | Site em loopback, `GET /healthz` com HTTP 200 e worker PHP-FPM com o UID dedicado |
| Exposição web | POST recusado e caminhos administrativos e privados sem rota pública |
| Primeiro administrador | Senha lida e confirmada sem eco. Conta única criada em SQLite privado e hash Argon2id conferido. |
| Isolamento | Configurações e estado dos serviços existentes preservados, ambiente temporário removido |

O administrador criado pertenceu ao banco descartável do ensaio. Login HTTP, sessões, segundo fator, recuperação administrativa e ativação permanente pertencem às etapas seguintes. [Procedimento de validação](../installation/INSTALLATION.md#validar-a-base-do-painel-e-o-primeiro-administrador)
