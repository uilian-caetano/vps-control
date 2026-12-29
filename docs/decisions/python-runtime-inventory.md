# Inventário de runtime por site (proposta de migração 5 → 6)

Cada domínio ou subdomínio com conta própria terá um único runtime de aplicação: PHP/HTML, Python WSGI ou Python ASGI. Aliases do mesmo site sempre herdam seu runtime, não criam processos extras. O recurso Python deve estar disponível por padrão no instalador, e a escolha no formulário de cadastro prepara e ativa automaticamente quando houver capacidade.

## Persistência e compatibilidade

Migração aditiva proposta:

```sql
ALTER TABLE sites ADD COLUMN runtime TEXT NOT NULL DEFAULT 'php'
    CHECK (runtime IN ('php', 'python-wsgi', 'python-asgi'));
PRAGMA user_version = 6;
```

Todas as linhas atuais recebem php; não se alteram IDs, domínios, aliases, timestamps, permissões ou publicação. O fingerprint canônico de sites PHP permanece idêntico ao anterior; para Python, o runtime selecionado é incluído no fingerprint. O agente root obtém a escolha do inventário confiável, nunca aceita a escolha de backend sem comprovar a identidade autorizada.

O código de transição reconhece 5 e 6, mas não inicia uma migração. Sem runtime Python homologado, publicação via adaptadores legados PHP é recusada para escolhas Python. O formulário atual permanece inalterado. O novo schema só será criado por operação explícita, com revisão da alteração e TOTP.

## Aplicação da migração

* O atualizador automático de código QA continua rejeitando qualquer diferença na árvore de migrações. Não alterar a base por efeito colateral de uma atualização.
* Preparar upgrade separado com backup verificado e manutenção exclusiva, fila vazia, política de operação única sem replay, execução em UID do painel, transação SQLite, integridade e chaves estrangeiras verificadas. Provar que todos os fingerprints PHP e contagens existentes foram preservados.
* Antes de habilitar o schema 6, garantir que o código ativo e a revisão de rollback suportem ambos os schemas; nunca reverter código para revisão incompatível. Se for necessário restaurar DB, somente após comprovar que não houve novas escritas, usando backup validado e aprovação explícita.
* Homologar primeiro em fixture/CI Debian com contas sintéticas, arquivos PHP existentes, backups e autenticação. Só depois expor a opção de migração no painel.
* Preparação dos pacotes Python exige avaliação separada. Em QA atual, APT simulou atualização de quatro pacotes Python 3.13 já instalados; a guarda existente recusou corretamente. Exibir plano exato e solicitar manutenção autorizada, sem desativar a guarda genérica de alterações de pacotes.

## Próximas etapas

Adapter Python por site para venv e app de partida private; socket systemd sob UID e limite de RAM/CPU; publicação Nginx HTTP, ACME e HTTPS com redirecionamento; status, retry e desativação verificáveis; gerência de arquivos de app sem expor código, ambiente virtual ou segredos na raiz pública; orçamento misto PHP+Python comprovado e trava independente do painel.

Status: compatibilidade de leitura e identidade em implementação, migração real ainda não preparada/ativada.
