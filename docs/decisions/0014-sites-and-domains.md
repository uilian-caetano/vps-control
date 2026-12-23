# ADR 0014 · Sites e domínios isolados

**Estado:** em implementação na Fase 04.

## Contexto

O agente da Fase 01 é um processo sem privilégios e aceita apenas `ping`. O PHP do painel não pode alterar contas Linux, Nginx ou PHP-FPM diretamente. A VM DEV usa loopback e não possui domínio público controlado.

## Decisão

Separar a validação pura de nomes e a geração de configuração da instalação privilegiada. O identificador do site e o domínio usam gramáticas restritas, sem caminhos, caracteres de configuração ou nomes ambíguos. A primeira validação será feita em staging local com `demo.test`, porta de loopback e PHP 8.4. Cada site terá UID, diretório e pool distintos. Uma futura operação privilegiada terá contrato próprio, identidade autenticada, lista de ações e rollback; não será adicionada ao agente `ping` sem rever a unidade systemd e o modelo de ameaças.

DNS, TLS e ativação de Nginx serão etapas separadas da criação do inventário. A publicação em endereço público e a emissão ACME exigirão domínio sob controle do mantenedor e homologação em VPS própria.

## Consequências

Os modelos de configuração são dados inertes até serem aprovados por um instalador com verificação de destinos, sintaxe, permissões e restauração. Essa separação permite testar rejeição de entradas malformadas no Windows e no Debian sem tocar serviços existentes.
