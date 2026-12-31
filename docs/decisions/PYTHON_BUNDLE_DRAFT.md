# Rascunho — publicação de aplicação Python própria

Não habilitar upload ou deploy nesta etapa; este rascunho descreve a fronteira
para implementação e homologação posterior. A VPS ainda exige comprovação de
pacotes e smoke real Python. O starter segue funcional e não é substituído.

- ZIP privado: application.py exporta app WSGI/ASGI conforme runtime cadastrado.
  Limites 4 MiB compactado, 8 MiB lido, 2 MiB por arquivo, 100 entradas,
  restrição dos formatos, nomes, tipos e profundidade. Sem dependências pip
  automáticas, binários, bancos ou arquivos de ambiente. Pacotes com imports
  relativos; dados mutáveis no caminho VPS_SITE_DATA.
- Não transportar ZIP pelo socket de controle limitado a 8 KiB, não aumentar
  globalmente o limite do agente e não usar pasta pública/SFTP para receber
  código. Criar intake dedicado 0700 do UID do painel, com tamanho, cotas,
  tempo de retenção e ID aleatório, sob diretório root não gravável pelo painel.
  O agente recebe somente slug, ID e SHA-256 do bundle, não caminho ou comando.
  Root confere inode/UID/tipo/nlink, tamanho e hash via descritor sem follow,
  lê arquivo como bytes limitados, valida ZIP sem executar código.
- Autorizar aplicação de plano exato com TOTP, confirmação, prova de gate,
  duas releases compatíveis e site ativo verificado. Travar publicação,
  remoção, runtime, backup e atualização enquanto houver transação. Plano
  só leitura; não revelar conteúdo privado ou erros brutos em logs públicos.
- Todo staging/renomeação de arquivos pertencentes ao site ocorre sob seu
  UID (não root), com caminhos fixos privados, modo restrito, sem seguir
  links e sem apagar estado desconhecido. Venv e data existentes preservados.
  Usar wrapper main:app fixo e pacote uploaded_app, que preserva rota
  de prova do inventário sem alterar unidade, Nginx, DNS ou TLS.
- Registrar journal root 0700 com hash do código anterior e candidato, estado
  do serviço e diretórios esperados antes da primeira mudança. Impedir que
  o socket dispare código durante a troca: parar socket e serviço próprios,
  conferir inatividade; ativar novamente unidade exata, testar HTTP 200 da
  aplicação e rota de prova, todas as identidades/isolamento e aliases
  HTTPS. Falha reverte só arquivos exatos previamente verificados, repõe
  serviço e prova resposta anterior. Se resultado não comprovável, bloquear
  repetição e preservar arquivos e diário. Sem executar código como root.
- CI: pacote válido, duplicado/traversal, symlink, expansão/cota, corrupção,
  alteração durante ingestão, TOTP/replay, rollback antes/depois da troca,
  WSGI/ASGI reais, banco data intacto, cross-site e shell negados.
- Não liberar porta externa SFTP, instalar dependência ou operar domínio real
  durante desenvolvimento/CI. Homologação segue no ambiente descartável
  após confirmação pelo mantenedor.
