# Fase 04 · Sites, domínios, DNS, TLS e PHP

**Versão:** 0.4.0 em desenvolvimento. **Build inicial:** 000020. **Estado:** implementação em andamento; primeira entrega validada na VM.

O mantenedor autorizou a Fase 04 inteira. A VM Debian 13 DEV será usada inicialmente com nomes e certificados locais; não há domínio público disponível. [Plano e critérios de aceite](PHASE_04_PLAN.md) · [ADR 0014](../decisions/0014-sites-and-domains.md)

## Primeira entrega

Foram adicionados validadores puros para identificador, domínio e versão PHP, e modelos de pool PHP-FPM e virtual host HTTP restrito ao loopback. Três testes locais passaram no Windows, incluindo rejeição de path traversal, injeção em configuração, nome de IP e TLD de teste no modo público. Nenhum serviço ou arquivo da VM foi alterado por esta entrega.

### Validação na VM Debian 13 DEV

O mantenedor executou o bloco offline `04-01-validar-modelos.txt`. A saída mostrou `OK SHA-256 do ensaio da Fase 04`, três testes aprovados em 0,002 s e `RESULTADO: modelos locais validados; configurações existentes preservadas.` O ensaio usou diretório temporário, sem instalação permanente. A primeira entrega está validada no escopo de modelos e rejeição de entradas.

## Consulta DNS de leitura · build 000021

O componente DNS aceita apenas um `SiteSpec` validado, invoca `getent` com lista de argumentos e prazo máximo de três segundos por família e retorna endereços A/AAAA sem abrir conexões com eles. Dois testes locais passaram: destino fixo e rejeição de entrada/prazo inválidos. A consulta ainda não foi executada na VM nem integrada ao cadastro persistente.

## Staging e rollback de arquivos · build 000022

O preparador cria exclusivamente, sob uma raiz temporária privada, o virtual host Nginx, o pool PHP-FPM, um arquivo de teste e um manifesto com SHA-256. Recusa domínio repetido, destino ocupado, diretório pai simbólico e rollback de arquivo alterado. O ensaio de integração cria dois sites sintéticos, testa a sintaxe Nginx por configuração independente e remove um site sem afetar o outro. Oito testes locais passaram; o teste de symlink será executado no Linux. A execução no Debian 13 aguarda o bloco offline. Este estágio não cria contas, não recarrega serviços e não deve ser aplicado à raiz real.

## Pendente

Provisionamento com contas e diretórios distintos, inventário persistente, integração autenticada com o painel, DNS, TLS, testes de isolamento, falha e rollback, pacote offline para MobaXterm, medição Lite e validação na VM. DNS público e emissão ACME exigem domínio controlado e ambiente externo apropriado. A fase não está encerrada.
