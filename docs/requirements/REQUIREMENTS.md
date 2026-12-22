# Requisitos iniciais

## Funcionais planejados

- Administrar autenticação, TOTP, sessões, usuários administrativos, recuperação e trilhas de auditoria.
- Hospedar sites com isolamento Linux, domínios, DNS, TLS, seleção PHP, gerenciador de arquivos e bancos de dados.
- Executar tarefas agendadas e operações autorizadas, administrar serviços e publicar por ZIP ou Git com inspeção, ativação e rollback.
- Medir recursos, sites, serviços e certificados e enviar alertas opcionais com retenção e deduplicação.
- Gerenciar regras de firewall, bloqueios IPv4 e IPv6, eventos de segurança e acesso administrativo com recuperação.
- Fazer backups externos verificáveis, restaurar dados e migrar aplicações com sincronização, validação e plano de retorno.
- Atualizar o painel com pacotes oficiais assinados, validação de compatibilidade, migração, verificação de saúde e recuperação via SSH.
- Oferecer e-mail e integrações de DNS e notificações como opções.

## Não funcionais

- Debian 13 como primeira plataforma, meta de VPS com 1 GB de RAM, independência de provedor e serviços opcionais por perfil.
- Interface responsiva, acessível e em português, com preparação para internacionalização, tema claro, escuro e automático, e recursos essenciais locais.
- Menor privilégio, isolamento entre sites, proteção de segredos, validação de entradas, controle de concorrência, limites de consumo e logs sem dados sensíveis.
- Instalação nativa verificável, idempotência, rollback e documentação que acompanhe o estado real.
- Distribuição gratuita, código aberto, auditoria de dependências e privacidade por padrão.

Consulte o [roadmap](../../ROADMAP.md), o [orçamento de recursos](../architecture/RESOURCE_BUDGET.md) e os [critérios de aceitação](ACCEPTANCE_CRITERIA.md).
