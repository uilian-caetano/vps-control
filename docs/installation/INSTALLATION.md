# Instalação

O instalador está previsto para a Fase 01. Os requisitos alvo são Debian 13, acesso administrativo autorizado por SSH, 1 GB de RAM no perfil Lite e capacidade de armazenamento a validar conforme os serviços.

O instalador deverá validar distribuição, arquitetura, serviços existentes, dependências, conectividade, portas, memória, disco e inodes. Deverá oferecer inspeção, dry-run, instalação idempotente, proteção de configurações existentes, recuperação e desinstalação segura. A inicialização deverá criar identidades de serviço, permissões e credenciais iniciais exclusivas, e conferir a saúde dos serviços configurados.

Consulte os [perfis](../architecture/RESOURCE_BUDGET.md) e o [guia de SSH](../development/SSH_SETUP.md) para preparar um ambiente de testes.
