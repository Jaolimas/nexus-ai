# 0016: Identidade visual

Data: 26/12/2026

## Contexto

A especificação (seção 15) pede uma paleta azul-escura. Depois de ver a demonstração, a pessoa responsável pediu uma interface no estilo da Apple, com Liquid Glass e um toque do Claude. O pedido dela vale mais do que a seção 15.

## Decisão

- **Vidro só no que flutua:** barra lateral, barra do celular, menu, faixa da demonstração, dicas e painel de entrada. O conteúdo fica em superfícies sólidas, onde é mais fácil ler.
- **O toque do Claude tem função.** O tom de argila é a única cor de destaque. A letra com serifa aparece só em texto escrito por um agente, para separar o que a IA escreveu do que o sistema registrou.
- **Tema claro ou escuro conforme o sistema da pessoa,** sem botão.
- **Letra do sistema:** San Francisco em aparelhos da Apple e Inter nos outros. Inter e Source Serif 4 têm licença livre e são servidas pela própria NEXUS.
- **Sem vidro para quem precisa:** com transparência reduzida, contraste alto ou um navegador sem o efeito, os fundos ficam sólidos.
- **Nada da Apple nem da Anthropic foi copiado:** nem fontes, nem ícones, nem logotipos. A marca com o N é própria.

## Alternativas

- **Vidro em tudo:** chama atenção, mas atrapalha a leitura de relatórios e tabelas.
- **Refração como a do material da Apple:** no navegador, depende de filtros que não funcionam em todos. O efeito aqui usa desfoque, saturação e uma borda iluminada.

## Consequências

- O vidro é uma aproximação, e não o material da Apple.
- O desfoque usa mais a placa de vídeo. Por isso ele fica em poucas peças.
- Texto novo escrito por um agente precisa da classe `font-voice`, e texto do sistema não pode usá-la.
- Contraste calculado: texto a partir de 4,9:1 no tema claro e 4,88:1 no escuro. A argila clara (3,12:1 no branco) só preenche formas.
