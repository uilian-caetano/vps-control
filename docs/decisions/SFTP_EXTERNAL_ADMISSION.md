# SFTP externo: proposta de fronteira controlada (rascunho)
Data 31/12/2026 · Base QA 306. Nenhuma configuração da VPS foi alterada.

## Escolha
Manter o daemon SFTP existente, suas identidades privadas, chroot, métodos de autenticação e porta 2222. Não usar SSH administrativo como ponte de clientes. Uma futura geração explicitamente habilitada pode escutar também em um endereço IPv4 comprovadamente pertencente à VPS, não em wildcard. Um filtro de entrada independente e de propriedade comprovada restringe somente TCP 2222 a endereços exatos de clientes autorizados (não toda a internet); loopback continua disponível para ensaio local. Conservar o IP remoto no sshd: não usar proxy TCP que oculte origem. IPv6 externo continua recusado. Porta 22, 80, 443, painel, regras alheias e DNS não fazem parte do plano.

## Implementação em etapas
1. Modelo puro com estado padrão fechado e endpoint/clientes exatos. Sem comandos, sem alterações reais. A geração proposta não é credencial nem autorização.
2. Fixture Debian descartável com namespaces servidor, cliente permitido e cliente negado, rede veth sem saída. Provar firewall antes do listener, IPv4 permitido com hostkey verificada, IP não permitido/IPv6 recusados; chroot, ausência de shell e de forwarding, senhas/chaves com usuário curto. Testar mudança de lista e rollback, listener com configuração inesperada, origem de rede divergente, interrupção em cada etapa, reinício e atualização/rollback da release.
3. Inventário real somente leitura: interface/endereço local e rota, limites de RAM, estado do nftables/provedor, portas, geração SFTP e serviços protegidos. Provar snapshot e console de recuperação; não assumir que a regra do provedor permite tráfego. Mostrar plano com destino exato, origens, impactos e hash. Sem abertura automática.
4. Coordenador transacional dedicado, com trava global, contas e firewall; mínimo privilégio e comandos fixos. Preparar guarda de entrada estreita antes da alteração do listener; provar ambas as camadas. Em caso de falha parar somente listener próprio e restaurar a geração local comprovada, nunca editar SSH/admin/firewall de terceiros. Estado intermediário mantém porta fechada. Exigir autorização explícita no painel. Aplicar a redução/revogação de origem antes da reabertura, e não remover proteção enquanto o listener público estiver presente. Atualização do painel não habilita exposição.
5. Publicar só após revisão, testes integrais, e aprovação de QA. A homologação real externa, com um IP de origem específico e temporário, exige autorização separada de Uilian; usuário/chave temporários e revogação verificada. A liberação permanente é outra decisão.

## Critério de aceite
- Endereço explícito no inventário; nunca 0.0.0.0 ou ::.
- Origem IPv4 exata /32, sem texto de comando, CIDR amplo ou regras em outra porta.
- Listener local existente preservado; acesso externo desativado por padrão.
- Firewall de propriedade exata, proteção instalada antes de abrir listener; IP negado é realmente negado no kernel; reverter/reiniciar não abre a porta.
- Nenhuma edição de SSH administrativo, DNS, arquivos de site de cliente ou provedor sem decisão explícita.
