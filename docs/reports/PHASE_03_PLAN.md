# Fase 03 · Plano de dashboard e monitoramento

**Versão prevista** 0.3.0 · **Estado** aprovado pelo mantenedor. [Relatório de implementação](PHASE_03.md)

O painel administrativo mostrará o estado da VM, o histórico recente e falhas de coleta. O perfil Lite usa como ponto de partida uma coleta por minuto, sete dias de retenção e a meta de até aproximadamente 500 MiB de RAM em repouso. [Roadmap](../../ROADMAP.md) · [Orçamento de recursos](../architecture/RESOURCE_BUDGET.md)

## Etapas propostas

1. **Coleta local.** Implementar um coletor CLI sem root, com fontes fixas, para CPU, carga média, RAM, swap, espaço e inodes do sistema de arquivos raiz e tempo de atividade. Calcular CPU por diferença entre amostras e tratar reinício, contadores inválidos e leituras indisponíveis. Reutilizar o `ping` do agente quando o socket estiver disponível. Mostrar a saúde do painel e do agente com prazo de resposta curto.
2. **Histórico.** Gravar as amostras em um SQLite privado separado do banco de autenticação. Prever índice por horário, expiração após sete dias, escrita serializada e consultas limitadas. Com uma linha por minuto, a meta é cerca de 10.080 amostras brutas por VM. Preparar um timer dedicado à coleta para a instalação futura e usar execução temporária na validação.
3. **Dashboard.** Adicionar uma visão responsiva em português após o login e o TOTP, com resumo, horário da última amostra, gráficos e histórico de uma hora, 24 horas e sete dias. Usar recursos locais e limitar a quantidade de pontos de cada gráfico. Registrar condições de alerta local, como disco alto ou coleta atrasada, com deduplicação e recuperação. A atualização do dashboard respeitará o prazo de inatividade da sessão.
4. **Verificações iniciais de saúde.** Usar alvos locais definidos na implantação de teste para verificar disponibilidade e vencimento de certificado. A integração com sites cadastrados depende da Fase 04. Os canais externos de notificação ficam para uma entrega posterior. [Requisitos do projeto](../requirements/REQUIREMENTS.md) · [Contrato do agente](../architecture/AGENT_PROTOCOL.md)

## Riscos e controles

| Risco | Controle proposto |
| --- | --- |
| Dois workers do perfil Lite ocupados por consultas ou componentes lentos | Coleta fora das requisições HTTP, prazos curtos e histórico com pontos limitados. Medir repouso e carga antes de manter os valores iniciais. |
| Crescimento ou contenção no SQLite | Banco de métricas separado, retenção indexada, escritor serializado e teste de concorrência e de falha de gravação. |
| Métrica atrasada ou incorreta parecer um resultado real | Exibir horário e estado da última coleta, marcar leituras indisponíveis e testar lacunas, falta de permissão e reinício. |
| Exposição de dados da VM ou perda da expiração de sessão | Exigir sessão administrativa com TOTP, oferecer apenas métricas e alvos aprovados, usar fontes fixas e testar que a atualização em segundo plano não estende a sessão. |
| Interferência no painel DEV instalado | Executar site, pool, coleta e banco descartáveis, em caminhos e portas próprios. Registrar a condição dos serviços e os arquivos de configuração selecionados antes e depois. |

## Validação na VM Debian 13

1. Rodar no MobaXterm um bloco offline da revisão testada no CI, com SHA-256. O ensaio sobe Nginx e PHP-FPM temporários em uma porta livre de loopback, com certificado de teste, credenciais sintéticas e bancos descartáveis. Qualquer túnel usado pelo navegador terá porta local própria e ficará em `127.0.0.1`.
2. Comparar CPU por intervalo, memória e swap com contadores de `/proc`, e espaço e inodes com `df`. Testar CPU indisponível na primeira amostra, falhas de leitura, expiração e alertas com dados sintéticos. Exercitar a frequência real de um minuto e validar sete dias de retenção com datas de teste.
3. Validar acesso com e sem sessão, TOTP, expiração, histórico com lacunas e indisponibilidade do coletor. Exercitar a interface no Firefox pelo túnel temporário, com a CA autorizada pelo cliente ou pela TI, conforme aplicável.
4. Repetir as medições Lite de repouso e carga controlada. Registrar CPU, RAM, swap, eventos de OOM, latência do dashboard e tamanho do banco de métricas. Confirmar o limite de pontos do histórico, a saída dos processos temporários e a preservação dos arquivos e serviços permanentes.

O aceite exige métricas coerentes com as leituras da VM no mesmo intervalo, controle de acesso e expiração de sessão verificados, histórico limitado à janela definida, evidência de carga no perfil Lite e restauração do estado inicial após a limpeza do ensaio. A ativação permanente do coletor e do dashboard depende de autorização após a leitura dos resultados. [Medição Lite da Fase 02](PHASE_02.md#medição-da-autenticação-no-perfil-lite-na-vm-debian-13)
