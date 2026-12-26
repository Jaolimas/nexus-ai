# 0017: instalador do Windows

Data: 26/12/2026

**Decisão.** Quem baixa o projeto instala com dois cliques em `Instalar-NEXUS.cmd`, que chama `scripts/windows/nexus.ps1` e cria dois atalhos. Não há um `.exe`: o script é texto, pode ser lido antes de rodar e não depende de uma assinatura digital paga. Node.js e uv são instalados pelo winget, só depois de a pessoa concordar.

**Aplicativo, sem terminal.** Os atalhos abrem `scripts/desktop.py` com o `pythonw`. Ele roda os serviços escondidos e mostra a NEXUS em uma janela do Edge ou do Chrome sem abas (`--app`), com perfil próprio. Assim não é preciso baixar o Electron, com mais de 100 MB. Sem esses navegadores, usa o padrão e mantém uma janela pequena para encerrar. Fechar a janela encerra os serviços, e se o aplicativo cair eles também param.

**A primeira conta** é criada em uma janela local, `scripts/first_account.py`, que chama a mesma função do `create-owner`. A [decisão 0003](0003-proprietario-por-cli.md) continua valendo: o site não tem cadastro, e criar a conta exige acesso ao computador.

**Uma biblioteca vai junto.** O `postgres.exe` do pacote `pixeltable-pgserver` 0.7.2 precisa da `libwinpthread-1.dll`, que o pacote não inclui. Ela costuma vir com o Git, e por isso a falta não aparecia nos testes. A cópia em `scripts/windows/bin` é a do Git para Windows 2.55.0.3, com licença que permite redistribuir. Um teste confere o SHA-256 e outro abre o PostgreSQL sem o Git no caminho.

**Banco isolado.** No Windows, o PostgreSQL roda em um terminal próprio e invisível. Antes, fechar o terminal da NEXUS derrubava só parte dele, e um processo órfão prendia a porta 55432. Se isso ainda acontecer, a abertura encerra o que restou, só quando a porta pertence ao servidor registrado na pasta de dados.

**Várias cópias, os mesmos dados.** A chave que protege sessões e segundo fator fica em `~/.nexus-ai/secret-key`, junto do banco. Uma segunda cópia do programa usa a mesma.

**Limites.** O Windows avisa que o arquivo veio da internet. Só o Windows de 64 bits (x64) foi testado. macOS e Linux seguem por comandos.
