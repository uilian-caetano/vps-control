# Hospedagem HTTP pública em desenvolvimento

A build 000081 introduz CLI administrativa experimental. Não é instrução para executar na VPS real antes da confirmação da entrega agrupada.

- Reserve o site a partir de um rascunho cadastrado via bind_site_inventory.py reserve SLUG.
- O operador root deve preparar /etc/vps-control-panel/public-hosting.json, arquivo regular seguro, contendo {"approved_ips":["IP_PUBLICO_APROVADO"]}. Substitua pelo IP global do servidor; nunca aceite o DNS como fonte de aprovação.
- O adaptador activate_hosting_site.py activate SLUG --confirm exige serviços Nginx e PHP-FPM globais e painel ativos, DNS exato para principal e aliases (até dez nomes), conta Linux verificada e ausência de conflito. Não altera DNS, não emite certificados, não executa comandos enviados pelo navegador.
- As configurações são novas, com diário em /var/lib/vps-control-hosting. PHP tenta responder a um probe aleatório criado e removido sob UID do site. Erros de sintaxe, recarga, probe ou inventário iniciam rollback; arquivos adulterados ou operação interrompida exigem revisão. O estado anterior do inventário é preservado.
- Integração web, worker, TLS e homologabilidade real continuam pendentes; não informe hospedagem pública operacional apenas a partir do CI.
