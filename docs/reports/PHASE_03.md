# Fase 03 · Dashboard e monitoramento

**Versão em desenvolvimento** 0.3.0 · **Build** 000010.

## Etapa 1 · Coletor e testes de leitura

O coletor `agent/src/collect_metrics.py` roda em uma conta sem privilégios root e emite um objeto JSON. Lê CPU agregada, carga média, RAM, swap e tempo de atividade em `/proc`. Para o sistema de arquivos raiz, usa `statvfs` e informa capacidade em bytes e contagem de inodes. O espaço reservado do sistema de arquivos pode fazer a soma de espaço usado e disponível ficar abaixo da capacidade total.

A primeira amostra de CPU guarda os contadores e apresenta `null` para o percentual. A leitura seguinte calcula a diferença desde que a referência corresponda à mesma inicialização e que os contadores sejam válidos. Dados indisponíveis ficam como `null`, com exceção da disponibilidade opcional do agente, que informa `unavailable` quando o `ping` falha. A opção `--check-agent` reutiliza o socket Unix e o `ping` existente, com prazo máximo de dois segundos. O ensaio na VM usa o coletor sem essa opção para evitar acionar o agente permanente.

### Validar no Debian 13

O bloco offline do MobaXterm verifica o SHA-256 antes de extrair o coletor e os testes para uma pasta temporária. Ele executa os testes sintéticos com a conta `vps-control-panel` e compara duas amostras sob a mesma conta com `/proc` e `df`. O ensaio mede a porcentagem de CPU entre as duas leituras, verifica o estado das unidades e confere a preservação dos arquivos de configuração selecionados. Em uma cópia revisada do repositório, os comandos equivalentes são:

```sh
python3 -B -m unittest discover -s agent/tests -p test_collect_metrics.py -v
sudo /usr/bin/python3 -I -B tests/integration/collector_read_smoke.py
```

Para uma coleta avulsa, a partir de uma cópia acessível à conta do painel:

```sh
sudo runuser -u vps-control-panel -- /usr/bin/python3 -I -B agent/src/collect_metrics.py
```

Passe a saída anterior pela entrada padrão com `--previous-stdin` para obter o delta de CPU. Os testes automatizados cobrem reinício, entradas inválidas, leituras parciais e respostas do agente. O CI no Debian 13 aprovou os testes e a comparação com `/proc` e `df` sob a conta sem root. O ensaio na VM do mantenedor permanece pendente. O histórico SQLite, a coleta periódica e a interface administrativa serão tratados nas próximas etapas do plano aprovado. [CI da Fase 03](https://github.com/uilian-caetano/vps-control/actions/runs/51200822518) · [Plano da Fase 03](PHASE_03_PLAN.md)
