# Integração de restauração ativa autenticada

Esta revisão liga o protocolo de restauração ativa à fila de hospedagem
por um único handoff protegido, com os dois locks nativos do Certbot
mantidos pelo pai. O plano não altera site nem abre portas. Cada confirmação
vincula site/fingerprint, cópia, inodes anteriores, recibo/chave do arquivo,
release compatível, recursos e a pausa temporária autorizada.

O worker dedicado já provado faz manutenção antes de iniciar materialização
da cópia, reutiliza o pipeline autenticado e verificação integral sob UID,
limpa plaintext do tmpfs, troca escopos em um único filesystem e retém os
originais. A recuperação do pai não executa troca ou arquivo novamente:
só retoma uma publicação original com inodes exatos ou restauração
comprovadamente concluída; mistura/deriva continua em revisão. Um candidato
parcial só pode ficar retido se o wrapper root 0700 e seus inodes
registrados forem comprovados. Mantém recuperação separada, sem apagar
originais, chaves, DNS ou certificados.

A interface oferece restauração ativa de PHP selecionado pela lista de
cópias após duas releases com suporte (mínimo 288). Requer confirmação
explícita de snapshot, pausa, substituição e retomada. A operação não
suporta aplicação Python ativa ou serviço SFTP/banco opcional ativo.
Homologação planejada: fixture completa real reutiliza o backup PHP ativo
criptografado do CI, modifica somente dados sintéticos, comprova
plano/recibo/worker/cgroup/locks, restaura PHP e SQLite originais sob UID,
preserva estado anterior retido e confirma resposta HTTP. A recuperação
parental de queda ainda precisa da prova real de interrupção; as decisões
de inodes e contrato têm testes locais.
