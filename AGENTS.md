# Instruções de desenvolvimento

Trabalhe com o mantenedor em português do Brasil. Leia [PROJECT_STATUS.md](PROJECT_STATUS.md) e [ROADMAP.md](ROADMAP.md), confira o Git e preserve as alterações existentes. Consulte [PROJECT_CONTEXT.md](PROJECT_CONTEXT.md) e os documentos técnicos pertinentes. Apresente o plano e os riscos antes de iniciar cada fase. Execute apenas a fase autorizada.

## Arquitetura e organização

O painel em PHP ficará em `src/`. O agente Python ficará em `agent/` e só aceitará operações estruturadas autorizadas por socket Unix. O PHP roda sem privilégios root. O instalador do Debian 13 fica em `installer/`, as migrações em `database/` e os testes compartilhados em `tests/`. Veja o [mapa do repositório](docs/development/DEVELOPMENT.md) e a [arquitetura](docs/architecture/ARCHITECTURE.md).

## Segurança e autorização

Use menor privilégio, validação independente, isolamento e recuperação verificável. Inventários, configurações e relatórios particulares ficam em `.local/`. Mantenha chaves pessoais, credenciais e dados reais fora do Git e das saídas públicas. Revise conteúdo, índice e histórico antes de publicar.

Peça autorização para iniciar outra fase, autenticar por SSH no ambiente do mantenedor, alterar sistemas externos, publicar pela primeira vez, mudar licença ou visibilidade, executar operações destrutivas ou lançar uma versão estável. Evite mudanças globais de ferramentas e jamais contorne restrições do ambiente. Na Fase 00, mantenha o ambiente Debian intacto e limite a atividade remota autorizada à inspeção.

## Entrega e continuidade

Use SemVer, um build numérico incremental e Conventional Commits. Mantenha `main` para entregas revisadas e crie branches `feature/*`, `fix/*` ou `release/*` conforme necessário. Registre decisões em `docs/decisions/`. Execute verificações aplicáveis e marque como pendente o que não tiver evidência.

Ao encerrar, atualize [PROJECT_STATUS.md](PROJECT_STATUS.md) com versão, build, fase, atividade, testes, problemas, pendências e próxima atividade autorizada. Registre evidências em `docs/reports/` ou `.local/reports/` conforme sua sensibilidade. Aguarde aprovação da fase seguinte. Veja o [processo de publicação](docs/operations/RELEASE_PROCESS.md).
