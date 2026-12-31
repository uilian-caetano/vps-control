# Instruções de desenvolvimento

Trabalhe com o mantenedor em português do Brasil. Leia [PROJECT_STATUS.md](PROJECT_STATUS.md) e [ROADMAP.md](ROADMAP.md), confira o Git e preserve as alterações existentes. Consulte [PROJECT_CONTEXT.md](PROJECT_CONTEXT.md) e os documentos técnicos pertinentes. Trabalhe em somente duas etapas. Etapa 1 autorizada para desenvolvimento integral, integração, otimização, testes não destrutivos e publicação revisada em feature/lite-qa. Etapa 2 exige autorização para instalação e homologação real. Fases anteriores são histórico. Sem force push, merge em main ou alterações reais sem autorização. Atualize VERSION e BUILD a cada entrega.

## Entrega experimental e homologação

Em 28/12/2026 o mantenedor decidiu encerrar a preparação da entrega alpha e validar recursos implementados na VPS de teste, com correções incrementais. Consulte docs/installation/QA_TRIAL.md. Não apresente módulos ausentes como implementados. Não trate a QA como produção estável nem altere servidor/DNS sem autorização específica. Preserve os critérios de segurança e aceite de release estável.

## Arquitetura e organização

O painel em PHP ficará em `src/`. O agente Python ficará em `agent/` e só aceitará operações estruturadas autorizadas por socket Unix. O PHP roda sem privilégios root. O instalador do Debian 13 fica em `installer/`, as migrações em `database/` e os testes compartilhados em `tests/`. Veja o [mapa do repositório](docs/development/DEVELOPMENT.md) e a [arquitetura](docs/architecture/ARCHITECTURE.md).

## Segurança e autorização

Use menor privilégio, validação independente, isolamento e recuperação verificável. Inventários, configurações e relatórios particulares ficam em `.local/`. Mantenha chaves pessoais, credenciais e dados reais fora do Git e das saídas públicas. Revise conteúdo, índice e histórico antes de publicar.

Peça autorização para iniciar outra fase, autenticar por SSH no ambiente do mantenedor, alterar sistemas externos, publicar pela primeira vez, mudar licença ou visibilidade, executar operações destrutivas ou lançar uma versão estável. Evite mudanças globais de ferramentas e jamais contorne restrições do ambiente. Na Fase 00, mantenha o ambiente Debian intacto e limite a atividade remota autorizada à inspeção.

## Entrega e continuidade

Use SemVer, um build numérico incremental e Conventional Commits. Mantenha `main` para entregas revisadas e crie branches `feature/*`, `fix/*` ou `release/*` conforme necessário. Registre decisões em `docs/decisions/`. Execute verificações aplicáveis e marque como pendente o que não tiver evidência.

Ao encerrar, atualize [PROJECT_STATUS.md](PROJECT_STATUS.md) com versão, build, fase, atividade, testes, problemas, pendências e próxima atividade autorizada. Registre evidências em `docs/reports/` ou `.local/reports/` conforme sua sensibilidade. Registre o ponto de retomada. Veja o [processo de publicação](docs/operations/RELEASE_PROCESS.md).

## Smart Installer · regras do prompt mestre

Preserve o escopo completo e a metodologia em duas etapas. Continue na fase autorizada sem repetir o planejamento ou pedir aprovações rotineiras. As confirmações administrativas abaixo pertencem ao produto.

### 1. ANÁLISE E RECOMENDAÇÃO

Desenvolva um mecanismo independente de análise da infraestrutura.

Identifique:

- Sistema operacional.
- Arquitetura.
- CPU.
- RAM total e disponível.
- Swap.
- Disco e inodes.
- Serviços existentes.
- Portas utilizadas.
- Consumo atual.
- Pressão de memória.
- Dependências.
- Compatibilidade.

Após a análise, apresente:

- Perfil sugerido.
- Componentes essenciais.
- Componentes recomendados.
- Componentes opcionais.
- Componentes não recomendados.
- Componentes incompatíveis.
- Estimativa de consumo individual e agregado.
- Margem estimada de recursos.
- Justificativa das recomendações.

A análise deverá ser não destrutiva e não poderá instalar, ativar, remover ou reconfigurar componentes.

Uma recomendação não representa autorização para instalação.

### 2. MODOS DE INSTALAÇÃO

Implemente cinco modos independentes.

#### Modo 1 — Análise e recomendação

Somente analisar a infraestrutura e apresentar recomendações.

Não alterar o servidor.

#### Modo 2 — Instalação automática essencial

Após confirmação inicial do usuário, instalar automaticamente somente a estrutura essencial:

- VPS Control completo.
- Nginx.
- PHP-FPM.
- SQLite.
- Agente administrativo.
- Autenticação.
- 2FA.
- Segurança fundamental.
- Monitoramento.
- Central de Componentes.

Dimensionar os serviços automaticamente conforme os recursos detectados.

Não instalar serviços opcionais apenas porque foram recomendados.

Todos os módulos deverão estar presentes na interface do painel, mesmo quando suas dependências ainda não estiverem instaladas.

#### Modo 3 — Instalação recomendada

Apresentar a configuração recomendada para o servidor.

Exibir todos os componentes que serão instalados, dependências, estimativa de consumo e impacto.

Solicitar confirmação.

Após confirmação, instalar automaticamente os componentes aprovados.

#### Modo 4 — Instalação personalizada

Permitir que o usuário selecione individualmente os componentes desejados.

Recalcular dependências e orçamento de recursos conforme as escolhas.

Impedir configurações incompatíveis ou que ultrapassem limites críticos de segurança e capacidade.

Apresentar resumo e solicitar confirmação antes de executar.

#### Modo 5 — Instalação completa compatível

Selecionar todos os componentes disponíveis e compatíveis com a infraestrutura.

Apresentar conflitos, dependências, alternativas e impacto estimado.

Não instalar simultaneamente mecanismos conflitantes, como MariaDB e MySQL, por padrão.

Solicitar confirmação antes de executar.

### 3. MENU DO INSTALADOR

Implementar:

1. Analisar servidor e apresentar recomendações.
2. Instalação automática essencial.
3. Instalação recomendada.
4. Instalação personalizada.
5. Instalação completa compatível.
6. Diagnóstico.
7. Reparação.
8. Atualização.
9. Desinstalação.
0. Sair.

### 4. CENTRAL DE COMPONENTES

Todos os componentes opcionais deverão permanecer disponíveis no painel administrativo.

Permitir:

- Instalar.
- Ativar.
- Desativar.
- Configurar.
- Atualizar.
- Reparar.
- Desinstalar.
- Consultar dependências.
- Consultar consumo.
- Consultar recomendações.

Antes de cada instalação, executar novamente a análise de capacidade.

Classificar os componentes como:

- Essencial.
- Recomendado.
- Compatível.
- Compatível com ressalvas.
- Não recomendado.
- Incompatível.

Permitir instalar componentes não recomendados quando forem tecnicamente compatíveis, mediante apresentação dos riscos e confirmação administrativa.

Bloquear componentes incompatíveis ou que representem risco crítico para o funcionamento do servidor.

Não permitir desativar proteções fundamentais de segurança.

Preservar aplicações, bancos e dados existentes.

### 5. RECOMENDAÇÕES CONTÍNUAS

Disponibilizar uma área denominada:

Servidor > Recomendações.

Apresentar sugestões de:

- Otimização de memória.
- Ajustes PHP-FPM.
- Ajustes Python.
- Ajustes MariaDB e MySQL.
- Expansão de disco.
- Ajustes de swap.
- Instalação de componentes.
- Desativação de serviços desnecessários.
- Atualizações.
- Segurança.
- Backups.

Permitir que o administrador aplique individualmente as recomendações pelo painel.

Não executar automaticamente nenhuma recomendação sem autorização.

Quando detectar upgrade de CPU, RAM ou armazenamento, recalcular as recomendações.

Não exigir reinstalação do VPS Control.

### 6. REGRA DE ARQUITETURA

Utilize mecanismos separados para:

- Inventário de infraestrutura.
- Avaliação de capacidade.
- Motor de recomendações.
- Catálogo de componentes.
- Resolução de dependências.
- Plano de instalação.
- Executor de operações administrativas.
- Validação.
- Auditoria.
- Rollback.

Reutilize esses mecanismos tanto no instalador de terminal quanto no painel web.

Não duplique regras de negócio.

A interface completa deverá ser disponibilizada independentemente do modo de instalação escolhido.

A diferença entre instalações estará nos serviços instalados, ativos e nos respectivos limites de recursos, não no código-fonte do VPS Control.

## Separação de privilégios (decisão do mantenedor)

Somente o Super Administrador criado pelo instalador executado por root pode administrar o servidor, instalar componentes, atualizar o painel ou alterar políticas globais. A senha do painel é distinta da senha Linux root; nunca solicitar nem armazenar a senha root em formulários web. Contas de hospedagem devem usar autenticação e autorização separadas, acesso negado por padrão, escopo por site atribuído e validação independente no agente/worker. O perfil consulta é somente leitura. Não habilitar contas de clientes antes de testar acesso cruzado, IDOR, escalada de privilégio e isolamento de arquivos e processos. Atualizações web exigem senha administrativa, TOTP novo, pacote assinado com chave confiável instalada por root, executor dedicado, backup e rollback. Nenhuma execução arbitrária de comandos pelo navegador. A fronteira provisória da build 000076 aceita apenas o administrador único já existente; não constitui RBAC multiusuário completo.
