# 0014. Quadro completo, workflows prontos e relatórios

Data: 26/12/2026

## Contexto

A especificação pede 47 agentes, 30 skills, oito workflows e uma página de relatórios. Até a Sprint 8, só os quatro executivos trabalhavam, e todo plano era escrito pelo CEO, com duas chamadas de IA antes da primeira tarefa.

## Decisão

### Agentes

- Os 47 cargos têm definição em `backend/agents/employees/<departamento>/`: missão, responsabilidades, o que não faz, ferramentas, skills, limites e permissões. Cada um recebe só o que usa, e só líderes delegam.
- Nenhum é ativado automaticamente. Uma pessoa ativa cada agente, ou a equipe de um workflow de uma vez. Ativar não gasta IA.
- Agentes de tecnologia propõem mudanças em texto. Não executam código nem acessam repositórios, porque ainda não há um ambiente isolado para isso.
- A auditoria e a qualidade ganharam três consultas à própria NEXUS: desempenho, trilha de auditoria e estado do sistema. Elas devolvem só contagens e situações, nunca o conteúdo das tarefas.

### Workflows

- Um workflow é um arquivo YAML em `backend/workflows/templates`, com perguntas, tarefas, critérios e quem escreve o relatório. Ele cria uma missão comum: aprovação do plano, revisão, limites, custos e retomada são os mesmos.
- O plano já vem pronto e vai direto para a aprovação da pessoa, sem chamadas de IA. Se ela pedir mudanças, o CEO refaz o plano e o COO valida.
- A missão guarda o código e a versão do workflow. Mudar o conteúdo exige aumentar a versão.
- Uma tarefa opcional pode falhar sem derrubar o trabalho. O relatório diz o que faltou.
- O recrutamento não faz ranking nem indica quem contratar. A tela pede para tirar dados pessoais antes de colar um currículo.

### Relatórios

- O relatório é o resultado já gravado da missão, separado em fatos, conclusões e hipóteses, com a origem de cada um. Não há uma cópia que possa divergir.
- O download é em Markdown, com o conteúdo escapado. Relatórios confidenciais só aparecem para quem administra documentos; os outros veem quantos estão ocultos.

### Fontes novas

- **NVD** (vulnerabilidades) e **leitura de páginas** funcionam sem cadastro. **Dados Abertos** pede chave gratuita, e **SEC EDGAR** pede um e-mail de contato.
- O leitor de páginas só abre endereços públicos que a pessoa escreveu no pedido.

## Diferenças em relação à especificação

- A especificação sugere validar com dez agentes antes de cadastrar os demais. O ciclo foi validado com quatro, nas Sprints 3 a 8, e os outros 43 entraram juntos, desativados.
- Os relatórios são exportados só em Markdown.

## Avaliação

Em 26/12/2026, com o Claude Opus 5.6 (`tests/evaluation/test_workflow.py`), ao custo equivalente de US$ 1,05:

- **Recrutamento**, com dois currículos fictícios: do plano ao relatório sem interrupção, em 1 minuto e 22 segundos e US$ 0,71. As quatro entregas passaram na primeira revisão. Idade e filhos, colocados de propósito em um currículo, não entraram na análise. Não houve ranking. O relatório apontou divergências entre as próprias entregas.
- **Cybersecurity Analyst**, com a NVD real: achou falhas do PostgreSQL e disse que a lista era parcial. Cinco das sete consultas à NVD foram recusadas, porque o agente fez várias seguidas e o limite é de 2 a cada 30 segundos.
- **Competitor Analyst**, com `example.com`: disse que a página não tem oferta para comparar e não inventou uma.

A amostra é pequena: 6 dos 43 agentes novos e 1 dos 8 workflows.

## Consequências

- Os outros 37 agentes novos e sete workflows foram testados só com respostas roteirizadas ou pela conferência das definições. Convém avaliar cada um com o Claude real antes de confiar nele.
- Workflows de oito tarefas devem custar mais que o recrutamento e podem parar no limite de US$ 1,50. O limite pode ser mudado ao criar a missão.
- Com US$ 2 em 24 horas, cabem perto de dois workflows de quatro tarefas por dia.
