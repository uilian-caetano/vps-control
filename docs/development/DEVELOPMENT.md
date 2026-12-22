# Desenvolvimento

Use uma VM Debian 13 isolada, com alvo inicial de 2 vCPUs, 1 GB de RAM e espaço para logs, artefatos e snapshots. NAT é suficiente em um host que faça redirecionamento local. Planeje um snapshot de base e valide SSH com uma referência confiável da chave do host. Veja o [guia SSH](SSH_SETUP.md) e o [orçamento de recursos](../architecture/RESOURCE_BUDGET.md).

## Organização do repositório

| Pasta | Conteúdo |
| --- | --- |
| `.github/` | Modelos de issues e pull requests. Workflows entram com verificações reais. |
| `.local/` | Configuração, inventário e relatórios particulares, ignorados pelo Git. |
| `src/` | Backend PHP, inicialização, configuração, rotas, recursos, arquivos públicos e estado de execução. |
| `agent/` | Implementação Python, operações, políticas e testes específicos. |
| `installer/` | Instalador Debian, perfis, modelos de configuração e validação. |
| `database/` | Migrações, schemas e dados de inicialização reproduzíveis. |
| `config/` | Valores padrão, exemplos e configurações genéricas por ambiente. |
| `scripts/` | Rotinas de desenvolvimento, publicação, manutenção e validação. |
| `tests/` | Testes unitários, integração, segurança, desempenho, instalador e ponta a ponta. |
| `docs/` | Arquitetura, requisitos, instalação, desenvolvimento, segurança, operações, migração, relatórios e decisões. |
| `releases/` | Notas e manifestos de entrega. |
| `tools/` | Ferramentas auxiliares do projeto. |
| `assets/` | Materiais públicos de identidade e documentação. |

Subdiretórios planejados usam `.gitkeep` enquanto estiverem vazios. A raiz reúne identidade, governança, versão, build e configuração do repositório.

## Fluxo de trabalho

Leia [AGENTS.md](../../AGENTS.md), [PROJECT_STATUS.md](../../PROJECT_STATUS.md) e [ROADMAP.md](../../ROADMAP.md). Execute somente as verificações da entrega atual. Registre detalhes do ambiente em `.local/inventory/` e evidências compartilháveis em `docs/reports/`.
