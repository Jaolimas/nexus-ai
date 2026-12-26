# 0017: instalador do Windows

Data: 26/12/2026

**Decisão.** Quem baixa o projeto instala com dois cliques em `Instalar-NEXUS.cmd`, que chama `scripts/windows/nexus.ps1` e cria dois atalhos. Não há um `.exe`: o script é texto, pode ser lido antes de rodar e não depende de uma assinatura digital paga. Node.js e uv são instalados pelo winget, só depois de a pessoa concordar.

**A primeira conta** continua sendo criada na janela, pelo mesmo `create-owner` da [decisão 0003](0003-proprietario-por-cli.md). Nada mudou na tela de entrada.

**Uma biblioteca vai junto.** O `postgres.exe` do pacote `pixeltable-pgserver` 0.7.2 precisa da `libwinpthread-1.dll`, que o pacote não inclui. Ela costuma vir com o Git, e por isso a falta não aparecia nos testes. A cópia em `scripts/windows/bin` é a do Git para Windows 2.55.0.3, com licença que permite redistribuir. Um teste confere o SHA-256 e outro abre o PostgreSQL sem o Git no caminho.

**Limites.** O Windows avisa que o arquivo veio da internet. Só o Windows de 64 bits (x64) foi testado. macOS e Linux seguem por comandos.
