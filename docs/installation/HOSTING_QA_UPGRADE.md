# Atualização agrupada de hospedagem QA (000074 → candidato)

Somente ambiente QA autorizado, com pacote de origem e commit conferidos. Não
altera DNS nem produção. HTTP público requer domínio existente, DNS exato para IP
aprovado e ausência de conflito. TLS público de hospedagens não está automatizado.

1. Confira estado com `install.sh --qa-status`, build e manifesto do painel,
   estado do agente original e serviços. Confirme snapshot recuperável. Faça
   backup privado e validado do SQLite via API de backup, chave MFA, configuração
   do painel, código, unidades e journal do agente. Não imprima segredos.
2. Obtenha artefato do CI da Fase 02 correspondente ao commit aprovado; valide
   SHA-256, REVISION, BUILD, estrutura, ownership root e ausência de conteúdo
   de terceiros ou symlinks no pacote. Extraia somente em diretório novo privado.
3. No pacote, use `python3 -I -B installer/debian/panel_release.py update` com
   terminal root e confirmação. O instalador adiciona somente o par de unidades
   de hospedagem ausente e mantém as unidades antigas; o painel valida HTTPS
   local e seus timers. Não use update se o manifesto divergir.
4. Execute `python3 -I -B installer/debian/manage_agent.py refresh-code`.
   Confirme a verificação do socket e a recusa de UID externo.
5. Execute `python3 -I -B installer/debian/hosting_runtime.py prepare --approved-ip IP_PUBLICO_APROVADO --confirm`
   somente depois de verificar o IP da QA e FPM mascarado, pool stock original
   e capacidade. O pool padrão compartilhado fica guardado; o pool ocioso
   possui socket root-only e não serve sites. O Nginx e painel existentes
   permanecem ativos.
6. Confira build, status do socket e timer, HTTPS do painel, PHP-FPM global,
   Nginx, memória e ausência de erro. Não criar DNS; teste um rascunho sintético
   autorizado, conta isolada e domínio somente se já existir um apontamento livre.

**Falha ou reversão:** antes de publicar sites, faça em ordem inversa:
`hosting_runtime.py restore --confirm` (se o runtime foi preparado),
`manage_agent.py restore-code` (se houve refresh),
`panel_release.py rollback` (se o código do painel foi atualizado).
A rotina do runtime recusa rollback se houver pools de sites; preserve
esses dados, revise manualmente. Nunca remova arquivos alterados nem restaure
um snapshot sobre atividades posteriores sem avaliar perda de dados. Revalide
HTTPS/painel, agente, Nginx, FPM mascarado e build original.

O ensaio de transição da árvore 000074 no CI usa callbacks systemd simulados;
o ensaio Nginx/PHP-FPM separado executa PHP e SQLite reais no Debian descartável
com alias sintético. A partida de unidades no systemd real só é confirmada na
homologação QA. Não denomine esta entrega alpha estável.
