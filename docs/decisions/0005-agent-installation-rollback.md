# ADR 0005 · Instalação e rollback do agente

**Estado** · Adotada na Fase 01.

O instalador aplica apenas os arquivos do agente e a ativação de seu socket. Reutiliza a inspeção de colisões e publica arquivos completos com um link exclusivo no mesmo sistema de arquivos. Interrompe se o destino surgir durante a instalação.

Um registro com acesso restrito mantém a fase da instalação, os arquivos publicados, seu conteúdo e identidade no sistema de arquivos, os diretórios criados e as identidades de serviço. Um bloqueio serializa operações do instalador. A ativação verifica demais unidades e complementos antes de iniciar o socket. O rollback compara o registro com o disco antes de parar unidades ou remover arquivos e preserva alterações externas.

A reversão mantém as contas de serviço sem login e o registro que associa seus UIDs e GIDs à instalação. Isso permite reinstalar com os mesmos IDs e evita reaproveitamento inadvertido. Uma criação de contas interrompida antes da confirmação permanece bloqueada para inspeção administrativa. Diretórios que ganharem conteúdo ou forem substituídos são preservados.
