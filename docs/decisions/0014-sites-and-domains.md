# ADR 0014 · Sites e domínios isolados

**Estado:** em implementação na Fase 04.

## Contexto

O agente da Fase 01 é um processo sem privilégios e aceita apenas `ping`. O PHP do painel não pode alterar contas Linux, Nginx ou PHP-FPM diretamente. A VM DEV usa loopback e não possui domínio público controlado.

## Decisão

Separar a validação pura de nomes e a geração de configuração da instalação privilegiada. O identificador do site e o domínio usam gramáticas restritas, sem caminhos, caracteres de configuração ou nomes ambíguos. A primeira validação será feita em staging local com `demo.test`, porta de loopback e PHP 8.4. Cada site terá UID, diretório e pool distintos. Uma futura operação privilegiada terá contrato próprio, identidade autenticada, lista de ações e rollback; não será adicionada ao agente `ping` sem rever a unidade systemd e o modelo de ameaças.

DNS, TLS e ativação de Nginx serão etapas separadas da criação do inventário. A publicação em endereço público e a emissão ACME exigirão domínio sob controle do mantenedor e homologação em VPS própria.

Antes de uma futura emissão pública, a política `site_public_policy.py` exige que o domínio venha de um inventário validado, não seja local, tenha resposta A/AAAA completa dentro do prazo e corresponda exatamente aos IPs públicos aprovados pelo mantenedor. Ela não faz conexão ao IP resolvido, não emite certificado e não muda o Nginx. A verificação HTTP-01 precisará de conectividade pública na porta 80, conforme a [documentação oficial da Let's Encrypt](https://letsencrypt.org/docs/challenge-types/). A emissão e renovação ficam bloqueadas até existir domínio controlado e ambiente QA apropriado.

O modelo `site_acme_plan.py` chama a política novamente antes de gerar a configuração e os argumentos. O virtual host proposto serviria apenas `/.well-known/acme-challenge/` do webroot isolado e retornaria 404 no restante. O Certbot seria invocado por vetor de argumentos, sem shell, no modo `certonly --webroot`, conforme a [documentação oficial do Certbot](https://eff-certbot.readthedocs.io/en/stable/using.html). O modelo é dado inerte: não instala Nginx, não executa Certbot e não altera a VM DEV. Um instalador QA futuro ainda precisará validar conectividade externa, contato, posse do domínio, certificado emitido, backup, reload e rollback.

A validação pós-emissão deve conferir a cadeia até uma CA confiável, a finalidade de servidor TLS, o nome esperado e o prazo restante antes de qualquer troca de configuração. A chave privada precisa corresponder à chave pública do certificado e permanecer em arquivo privado. `site_acme_certificate.py` aplica essas verificações com OpenSSL em arquivos preparados, sem reload ou cópia de segredos. A [documentação do OpenSSL](https://docs.openssl.org/3.0/man1/openssl-verification-options/) descreve as opções de cadeia, finalidade e nome; o [comando x509](https://docs.openssl.org/master/man1/openssl-x509/) oferece a checagem de vencimento. A futura implantação QA ainda precisa conferir a origem dos arquivos do Certbot e refazer a validação sob uma trava antes do reload.

O modelo inerte `site_acme_release.py` fixa a ordem da futura transação QA: trava por site, backup verificável, emissão em staging, validação do certificado, teste de sintaxe, troca atômica, reload e prova HTTPS. O rollback deverá restaurar a geração anterior sob a mesma trava. O executor privilegiado e a homologação em QA ainda não existem.

A biblioteca `site_acme_transaction.py` implementa a troca e restauração com operações de arquivo limitadas aos caminhos fornecidos pelo adaptador. Ela não é um ponto de entrada privilegiado. O adaptador QA deverá verificar UID root, caminhos fixos derivados do inventário, titularidade, DNS/IPs aprovados e estado dos serviços sob a trava, além de fornecer testes de sintaxe, reload e prova HTTPS. Gerações antigas e backups são preservados para investigação e reversão. Erro na restauração é comunicado como falha crítica, sem declarar sucesso.

## Consequências

Os modelos de configuração são dados inertes até serem aprovados por um instalador com verificação de destinos, sintaxe, permissões e restauração. Essa separação permite testar rejeição de entradas malformadas no Windows e no Debian sem tocar serviços existentes.
