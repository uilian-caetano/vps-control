# Contrato inicial do agente

O painel PHP-FPM falará com um agente local Python pelo socket Unix de fluxo `/run/vps-control/agent.sock`, com uma solicitação por conexão. O agente implementa `ping` na Fase 01. O systemd cria o socket e entrega o descritor ao serviço Python.

## Identidade e autorização

O diretório do socket é controlado por root, com modo `0750` e grupo dedicado de conexão. O socket deve ter modo `0660` e pertencer ao usuário do agente e ao grupo de conexão do painel. Aplicações hospedadas terão identidades separadas e ficarão fora desse grupo. Após aceitar a conexão e antes de ler o corpo, o agente deve consultar `SO_PEERCRED` e exigir o UID dedicado do PHP-FPM. A regra usa o UID da conexão, portanto o usuário do painel precisa ser exclusivo de seus workers. O log registra o UID verificado e o resultado. [Credenciais de socket no Linux](https://man7.org/linux/man-pages/man7/unix.7.html)

A operação deriva de um identificador explícito com validação própria. A fase inicial não requer que o agente rode como root. Operações privilegiadas futuras exigem decisão e desenho próprios.

## Enquadramento

- Solicitação e resposta são objetos JSON em UTF-8, encerrados por um único LF, com até 8 KiB por mensagem incluindo o LF. O agente processa somente a primeira mensagem e encerra a conexão após a resposta. O cliente deve aguardar uma única resposta e tratar EOF prematuro como falha de transporte.
- O agente deve aplicar um prazo total de dois segundos após aceitar a conexão, incluindo leitura e escrita, e limitar a quatro conexões ativas. A unidade solicita ao kernel uma fila de oito conexões pendentes.
- O objeto de solicitação exige somente `version`, `request_id`, `operation` e `params`. Rejeite campos desconhecidos, chaves duplicadas, JSON inválido e valores fora dos tipos especificados.
- `version` é o inteiro 1 e `request_id` é um UUID em formato canônico. `operation` é um identificador registrado e `params` é um objeto. `ping` aceita apenas o objeto vazio.

## Exemplos

Solicitação:

```json
{"version":1,"request_id":"4a1be4bf-8a33-4511-82fa-e9b6ce567193","operation":"ping","params":{}}
```

Resposta:

```json
{"version":1,"request_id":"4a1be4bf-8a33-4511-82fa-e9b6ce567193","ok":true,"result":{"status":"ok"}}
```

Falhas com `request_id` válido retornam `version`, `request_id`, `ok: false` e `error: {"code":"..."}`. O agente retorna `invalid_request`, `unsupported_version` ou `unknown_operation` para os erros de protocolo reconhecíveis. O código `internal_error` fica reservado para operações futuras. Identidade inválida, mensagem sem identificador recuperável e falhas de transporte podem encerrar a conexão sem resposta. Registre resultado, UID verificado, código de operação autorizado e identificador quando disponível. Mantenha conteúdo integral, argumentos e detalhes internos fora da resposta e dos logs.

## Critérios antes de ativar o serviço

Valide interoperabilidade PHP e Python, UID permitido e rejeitado, separação de usuários de sites, encerramento da conexão, limites de tamanho e prazo, concorrência e auditoria sem segredos. O preflight do instalador avalia a plataforma independentemente da futura disponibilidade do agente.
