# Contrato inicial do agente

O painel PHP-FPM falará com um agente local Python pelo socket Unix de fluxo `/run/vps-control/agent.sock`, com uma solicitação por conexão. O primeiro contrato cobre apenas `ping`. A interface será implementada em uma próxima entrega da Fase 01.

## Identidade e autorização

O diretório do socket deve ser controlado pelo serviço e permitir travessia somente ao grupo dedicado do painel. O socket deve ter modo `0660` e pertencer ao usuário do agente e ao grupo de conexão do painel. Aplicações hospedadas terão identidades separadas e ficarão fora desse grupo. Após aceitar a conexão e antes de ler o corpo, o agente deve consultar `SO_PEERCRED` e exigir o UID dedicado do PHP-FPM. PID e GID podem integrar a auditoria. O PID isolado não serve como critério de autorização. [Credenciais de socket no Linux](https://man7.org/linux/man-pages/man7/unix.7.html)

A operação deriva de um identificador explícito com validação própria. A fase inicial não requer que o agente rode como root. Operações privilegiadas futuras exigem decisão e desenho próprios.

## Enquadramento

- Solicitação e resposta são objetos JSON em UTF-8, encerrados por um único LF, com até 8 KiB por mensagem incluindo o LF. O agente deve encerrar a conexão após a primeira resposta. O cliente deve aguardar uma única resposta e tratar EOF prematuro como falha de transporte.
- O agente deve aplicar um prazo total de dois segundos após aceitar a conexão, incluindo leitura e escrita, e limitar a quatro conexões ativas e oito pendentes na configuração inicial.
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

Falhas com `request_id` válido retornam `version`, `request_id`, `ok: false` e `error: {"code":"..."}`. Códigos previstos são `invalid_request`, `unsupported_version`, `unknown_operation` e `internal_error`. Identidade inválida, mensagem sem identificador recuperável e falhas de transporte podem encerrar a conexão sem resposta. Registre resultado, UID verificado, código de operação autorizado e identificador quando disponível. Mantenha conteúdo integral, argumentos e detalhes internos fora da resposta e dos logs.

## Critérios antes de ativar o serviço

Valide interoperabilidade PHP e Python, UID permitido e rejeitado, separação de usuários de sites, encerramento da conexão, limites de tamanho e prazo, concorrência e auditoria sem segredos. O preflight do instalador avalia a plataforma independentemente da futura disponibilidade do agente.
