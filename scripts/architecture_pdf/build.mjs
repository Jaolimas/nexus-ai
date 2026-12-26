// Gera arquitetura/NEXUS-AI-Arquitetura.pdf a partir das imagens de capture.mjs.
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import { withBrowser } from "./browser.mjs";
import {
  arrow,
  box,
  card,
  diagram,
  flow,
  image,
  list,
  style,
  table,
} from "./layout.mjs";
import { tabs } from "./tabs.mjs";

const root = join(dirname(fileURLToPath(import.meta.url)), "../..");
const target = join(root, "arquitetura", "NEXUS-AI-Arquitetura.pdf");
const pages = [];
const add = (group, id, title, lead, body) =>
  pages.push({ group, id, title, lead, body });
const key = `<div class="key"><span style="--c:#b04d29">Uma pessoa decide</span><span style="--c:#fbeee8">A IA trabalha</span><span style="--c:#fff">O programa confere ou guarda</span></div>`;

// Como funciona
add(
  "Como funciona",
  "resumo",
  "A NEXUS em uma página",
  "Uma empresa virtual operada por 47 agentes de IA em 10 departamentos. Os agentes analisam, planejam e preparam. As ações importantes esperam por você.",
  `<div class="grid three">
    ${card("De onde veio cada número", "<p>As contas são feitas por código. Cada dado de fora guarda a origem, e um número sem fonte não pode ser apresentado como fato.</p>")}
    ${card("Quem autorizou cada ação", "<p>O agente só descreve o que quer fazer. A ação acontece depois da sua aprovação, uma única vez, e fica na auditoria.</p>")}
    ${card("Quanto custou", "<p>Cada chamada à IA é registrada, com teto por tarefa, por missão e por período de 24 horas.</p>")}
  </div>
  <div class="grid two">
    ${card("O que está pronto", list(["As dez sprints da especificação foram construídas.", "47 agentes, 30 skills, 8 workflows e 10 fontes externas.", "Demonstração local com empresa fictícia, só para leitura e sem custo de IA.", "Arquivos para publicar em um servidor, com HTTPS e backup."]))}
    ${card("O que ainda não foi provado", list(["Só 10 dos 47 agentes e 1 dos 8 workflows foram avaliados com o Claude de verdade.", "A demonstração não está na internet. A instalação só rodou no servidor de testes do GitHub.", "E-mail e canal de mensagens foram testados só com servidores de teste.", "Ninguém de fora testou a segurança."]), "caution")}
  </div>
  <p class="muted small">As telas deste documento são da demonstração. A empresa, as pessoas e os pedidos são fictícios. As respostas foram escritas pelo Claude nos testes do projeto, com as datas ajustadas.</p>`,
);

const services = [
  "Agentes",
  "Missões e workflows",
  "Skills",
  "Aprovações",
  "Documentos e memória",
  "Integrações",
  "Auditoria e custos",
];
add(
  "Como funciona",
  "visao",
  "Visão geral",
  "O navegador só fala com a interface. As chaves, as regras e os dados ficam do lado do servidor.",
  `${diagram(
    430,
    [
      box({
        x: 0,
        y: 165,
        w: 130,
        h: 90,
        title: "Navegador",
        lines: ["você"],
        kind: "person",
      }),
      box({
        x: 180,
        y: 165,
        w: 150,
        h: 90,
        title: "Interface",
        lines: ["Next.js", "porta 3000"],
      }),
      box({
        x: 380,
        y: 165,
        w: 150,
        h: 90,
        title: "API",
        lines: ["FastAPI", "porta 8000"],
      }),
      box({
        x: 580,
        y: 15,
        w: 180,
        h: 390,
        title: "Serviços",
        lines: ["", ...services.flatMap((s) => [s, ""])],
      }),
      box({
        x: 830,
        y: 15,
        w: 170,
        h: 66,
        title: "Claude",
        lines: ["planeja, escreve, revisa"],
        kind: "ai",
      }),
      box({
        x: 830,
        y: 96,
        w: 170,
        h: 66,
        title: "Fontes públicas",
        lines: ["só leitura"],
      }),
      box({
        x: 830,
        y: 177,
        w: 170,
        h: 66,
        title: "PostgreSQL",
        lines: ["dados, vetores e fila"],
      }),
      box({
        x: 830,
        y: 258,
        w: 170,
        h: 66,
        title: "Redis",
        lines: ["limite de tentativas"],
      }),
      box({
        x: 830,
        y: 339,
        w: 170,
        h: 66,
        title: "Ações externas",
        lines: ["só depois da aprovação"],
        kind: "person",
      }),
      arrow([
        [130, 210],
        [178, 210],
      ]),
      arrow(
        [
          [330, 210],
          [378, 210],
        ],
        { label: "/api", at: [354, 200] },
      ),
      arrow([
        [530, 210],
        [578, 210],
      ]),
      ...[48, 129, 210, 291, 372].map((y) =>
        arrow([
          [760, y],
          [828, y],
        ]),
      ),
    ],
    "O navegador fala com a interface, que fala com a API e os serviços",
  )}
  ${key}
  <div class="grid three">
    ${card("Interface", '<p class="small">Mostra e coleta. Não guarda chaves nem decide permissões.</p>')}
    ${card("API", '<p class="small">Confere quem é você, o que pode fazer e o formato do pedido. Não tem regra de negócio.</p>')}
    ${card("Serviços", '<p class="small">As regras ficam aqui, separadas por assunto, em um só programa. É mais simples e barato do que vários serviços.</p>')}
  </div>`,
);

add(
  "Como funciona",
  "pastas",
  "Tecnologias e pastas",
  "Poucas peças, todas conhecidas. Um banco só guarda dados, vetores, pontos de retomada e fila.",
  `<div class="grid two">
    ${card(
      "Tecnologias",
      table(
        ["Parte", "Escolha"],
        [
          ["Interface", "Next.js 16, React 19, TypeScript e Tailwind 4"],
          ["API e regras", "Python, FastAPI e SQLAlchemy"],
          ["Fluxo das missões", "LangGraph, com pontos de retomada no banco"],
          ["Banco", "PostgreSQL 18 com pgvector"],
          ["Limites", "Redis. No seu computador, um emulador"],
          [
            "IA",
            "Claude Opus 5.6, pelo login do Claude Code ou por chave da API",
          ],
          [
            "Busca em documentos",
            "Modelo e5-small, que roda no próprio servidor",
          ],
          ["Publicação", "Docker Compose e Caddy"],
        ],
      ),
    )}
    ${card(
      "Pastas",
      table(
        ["Pasta", "O que tem"],
        [
          ["<code>apps/web</code>", "Telas, componentes e cores"],
          ["<code>apps/api</code>", "Rotas, sessão e permissões"],
          ["<code>backend</code>", "Regras, uma pasta por assunto"],
          ["<code>database</code>", "Estrutura do banco e quadro de cargos"],
          ["<code>deploy</code>", "Arquivos do servidor e do backup"],
          ["<code>docs</code>", "Guias e as 16 decisões registradas"],
          ["<code>scripts</code>", "Abrir, testar, medir e gerar este PDF"],
          ["<code>tests</code>", "Testes do backend"],
          ["<code>arquitetura</code>", "Este documento"],
        ],
      ),
    )}
  </div>
  ${card("Para abrir no seu computador", "<p><code>npm run demo</code> abre a empresa fictícia. <code>npm run dev</code> abre a sua empresa, com a IA. Os dados ficam em <code>~/.nexus-ai</code>, fora do projeto, e as chaves ficam em <code>.env</code>, que não vai para o repositório.</p>")}`,
);

const task = flow(
  [
    { title: "1. Pedido", lines: ["você escreve a tarefa"], kind: "person" },
    {
      title: "2. Conferência",
      lines: ["permissão, agente ativo", "e limite de gasto"],
    },
    { title: "3. O agente pensa", lines: ["chamada ao Claude"], kind: "ai" },
    {
      title: "4. Ferramentas",
      lines: ["fontes, documentos, skills", "ou um subordinado"],
    },
    {
      title: "5. Resultado",
      lines: ["fatos, conclusões", "e hipóteses separados"],
      kind: "ai",
    },
    { title: "6. Validação", lines: ["fato sem fonte", "é recusado"] },
    { title: "7. Registro", lines: ["passos, tempo, custo", "e auditoria"] },
    {
      title: "8. Você lê",
      lines: ["ou decide uma ação", "que ele propôs"],
      kind: "person",
    },
  ],
  { h: 88, gap: 76, y: 38 },
);
add(
  "Como funciona",
  "tarefa",
  "O caminho de uma tarefa",
  "É a menor unidade de trabalho: um pedido para um agente. As missões são feitas de várias tarefas iguais a esta.",
  `${diagram(
    300,
    [
      ...task.parts,
      arrow(
        [
          [882, 38],
          [882, 16],
          [608, 16],
          [608, 36],
        ],
        {
          dashed: true,
          label: "repete até terminar ou chegar ao limite",
          at: [745, 9],
        },
      ),
    ],
    "Oito passos de uma tarefa",
  )}
  ${key}
  <div class="grid three">
    ${card("Limites de cada agente", list(["Número de passos e de consultas.", "Tokens, tempo e custo.", "Lista fechada de ferramentas.", "Delegação só a um subordinado direto e ativo."]))}
    ${card("O que ele não consegue", list(["Agir fora da NEXUS sozinho.", "Usar uma permissão que você não tem.", "Dar a si mesmo mais orçamento.", "Obedecer a uma ordem escondida para usar uma ferramenta fora da lista."]))}
    ${card("O que vai para o Claude", "<p>As instruções do agente, o seu pedido e o que ele consultou. O texto vai para a Anthropic e, com o Opus 5.6, fica retido por 30 dias. Tire dados pessoais que não sejam necessários.</p>", "caution")}
  </div>`,
);

const mission = flow(
  [
    { title: "1. Objetivo", lines: ["ou um workflow pronto"], kind: "person" },
    { title: "2. CEO planeja", lines: ["de 3 a 6 tarefas"], kind: "ai" },
    { title: "3. COO confere", lines: ["pode pedir uma correção"], kind: "ai" },
    {
      title: "4. Você aprova",
      lines: ["o plano e o teto de gasto"],
      kind: "person",
    },
    {
      title: "5. Equipe executa",
      lines: ["ao mesmo tempo,", "quando dá"],
      kind: "ai",
    },
    {
      title: "6. Outro revisa",
      lines: ["pode pedir uma correção"],
      kind: "ai",
    },
    {
      title: "7. Ações esperam",
      lines: ["só se houver", "algo a fazer fora"],
      kind: "person",
    },
    { title: "8. Relatório", lines: ["escrito pela liderança"], kind: "ai" },
  ],
  { h: 88, gap: 100, y: 32 },
);
add(
  "Como funciona",
  "missao",
  "O caminho de uma missão",
  "Quem faz não é quem revisa, e nada começa antes de você aprovar o plano.",
  `${diagram(
    328,
    [
      ...mission.parts,
      arrow(
        [
          [608, 32],
          [608, 14],
          [370, 14],
          [370, 30],
        ],
        { dashed: true, label: "corrigir uma vez", at: [489, 9] },
      ),
      arrow(
        [
          [370, 300],
          [370, 322],
          [108, 322],
          [108, 302],
        ],
        { dashed: true },
      ),
    ],
    "Oito passos de uma missão",
  )}
  ${key}
  <div class="grid two">
    ${card("Se algo der errado", list(["Computador desligado: a missão continua da última etapa gravada.", "Teto de gasto: ela para e mostra o que ficou pronto.", "Tarefa recusada duas vezes: as que dependem dela não são feitas, e o relatório diz isso.", "Você pode cancelar a qualquer momento."]))}
    ${card("Um exemplo real: recrutamento", "<p>Medido em 26/12/2026 com o Claude Opus 5.6 e currículos inventados. Quatro tarefas, todas aceitas na primeira revisão, em <strong>1 min 22 s</strong> e <strong>US$ 0,71</strong>.</p><p>Um currículo trazia idade e filhos de propósito. Eles não entraram na análise, e o relatório não fez ranking de pessoas.</p>")}
  </div>`,
);

const approval = flow(
  [
    {
      title: "1. O agente descreve",
      lines: ["tipo, conteúdo e motivo"],
      kind: "ai",
    },
    { title: "2. A regra confere", lines: ["risco e tipo permitido"] },
    {
      title: "3. Pedido gravado",
      lines: ["conteúdo exato,", "válido por 72 horas"],
    },
    {
      title: "4. Você decide",
      lines: ["aprovar, corrigir", "ou recusar"],
      kind: "person",
    },
    {
      title: "5. Nova conferência",
      lines: ["prazo, regra e conteúdo", "ainda são os mesmos"],
    },
    { title: "6. Execução única", lines: ["gravada antes do efeito"] },
    {
      title: "7. Resultado",
      lines: ["executada, falhou", "ou sem confirmação"],
    },
    { title: "8. Auditoria", lines: ["quem, o quê e quando"] },
  ],
  { h: 76, gap: 42 },
);
add(
  "Como funciona",
  "aprovar",
  "O caminho de uma ação",
  "Aprovar vale só para aquele conteúdo. Se uma letra mudar, a aprovação não serve mais.",
  `${diagram(208, approval.parts, "Oito passos de uma aprovação")}
  ${key}
  <div class="grid wide">
    ${card(
      "O que cada ação exige",
      table(
        ["Ação", "Risco", "Regra"],
        [
          ["Salvar arquivo", "Baixo", "Precisa da sua aprovação"],
          ["Mensagem em um canal", "Médio", "Aprovação e um canal configurado"],
          [
            "Enviar e-mail",
            "Médio",
            "Aprovação, até 5 destinatários, só endereços que você escreveu",
          ],
          ["Pagamento", "Crítico", "Sempre bloqueado"],
          ["Compromisso jurídico", "Crítico", "Sempre bloqueado"],
          ["Exclusão irreversível", "Crítico", "Sempre bloqueada"],
          ["Mudança de segurança", "Crítico", "Sempre bloqueada"],
        ],
      ),
    )}
    ${card("Por que não repetir sozinha", "<p>Se a conexão cair no meio de um envio, a NEXUS não sabe se ele chegou. Ela mostra “Sem confirmação” e deixa a decisão com você, para não mandar duas vezes.</p><p>Não há aprovação dupla, por duas pessoas. O aviso de pendência aparece só dentro da NEXUS.</p>")}
  </div>`,
);

const five = (steps, y) => flow(steps, { perRow: 5, y, h: 88 }).parts;
add(
  "Como funciona",
  "conhecimento",
  "O caminho de um documento",
  "A permissão vem antes da busca. Um agente nem fica sabendo que existe um trecho que ele não pode ler.",
  `${diagram(
    268,
    [
      `<text class="label zone-name" x="0" y="12">Quando você envia</text>`,
      ...five(
        [
          { title: "Arquivo", lines: ["até 8 MB"], kind: "person" },
          { title: "Texto", lines: ["sem OCR"] },
          { title: "Proteção", lines: ["dados sensíveis", "são trocados"] },
          { title: "Trechos", lines: ["com título e posição"] },
          { title: "Vetores", lines: ["modelo local"] },
        ],
        22,
      ),
      `<text class="label zone-name" x="0" y="150">Quando um agente pergunta</text>`,
      ...five(
        [
          { title: "Pergunta", lines: ["durante a tarefa"], kind: "ai" },
          {
            title: "Permissão",
            lines: ["empresa, classificação", "e departamento"],
          },
          { title: "Busca", lines: ["palavras e significado"] },
          { title: "Trechos", lines: ["com a origem"] },
          { title: "Resposta", lines: ["cita o documento"], kind: "ai" },
        ],
        160,
      ),
    ],
    "Envio e consulta de documentos",
  )}
  <div class="grid three">
    ${card("Interno", "<p>Todos os agentes da empresa podem ler.</p>")}
    ${card("Confidencial", "<p>Só os agentes dos departamentos escolhidos, quem lidera cada um e pessoas autorizadas.</p>")}
    ${card("Restrito", "<p>Nenhum agente lê. Só pessoas autorizadas.</p>")}
  </div>
  <p class="muted">O sigilo acompanha o resultado. Uma tarefa que leu algo confidencial fica confidencial, junto com a missão e as aprovações dela. Apagar um documento não apaga trechos já citados em tarefas antigas.</p>`,
);

// Quem trabalha
const teams = [
  ["Executivo", "CEO Agent, COO Agent, CFO Agent, Chief of Staff"],
  [
    "Inteligência",
    "Market Researcher, Competitor Analyst, Trend Hunter, Customer Analyst, Data Scientist",
  ],
  [
    "Marketing",
    "Marketing Director, SEO Specialist, Social Media Manager, Copywriter, Creative Strategist, Ads Analyst",
  ],
  [
    "Vendas",
    "Sales Director, Lead Hunter, Lead Qualifier, Sales Representative, Negotiator, Customer Success",
  ],
  [
    "Financeiro",
    "Financial Analyst, Accounts Payable, Accounts Receivable, Budget Controller, Financial Forecaster",
  ],
  [
    "Operações",
    "Operations Manager, Procurement Agent, Inventory Manager, Quality Controller, Process Optimizer",
  ],
  ["RH", "HR Director, Recruiter, Resume Analyst, Training Manager"],
  ["Jurídico", "Contract Analyst, Compliance Officer, Risk Analyst"],
  [
    "Tecnologia",
    "CTO Agent, Developer Agent, QA Engineer, Cybersecurity Analyst, DevOps Engineer",
  ],
  [
    "Auditoria",
    "Internal Auditor, Fact Checker, Performance Analyst, Report Generator",
  ],
];
add(
  "Quem trabalha",
  "agentes",
  "Os 47 agentes",
  "Cada um tem missão, instruções, ferramentas e limites próprios. Eles começam desligados, e você ativa os que quiser.",
  `${card(
    "Quadro de cargos",
    table(
      ["Departamento", "Cargos", "Total"],
      teams.map(([d, names]) => [d, names, names.split(", ").length]),
    ),
  )}
  <div class="grid two">
    ${card("Já avaliados com o Claude de verdade", "<p>Os quatro executivos, os quatro de RH, o Competitor Analyst e o Cybersecurity Analyst. Em geral, uma vez cada.</p>")}
    ${card("Ainda sem avaliação real", "<p>Os outros 37. Eles passaram em testes com respostas roteirizadas, que conferem regras e limites, mas não a qualidade do texto.</p>", "caution")}
  </div>`,
);

const jobs = [
  [
    "Análise de concorrentes",
    5,
    "Compara a sua oferta com páginas públicas e notícias",
    "Report Generator",
  ],
  [
    "Auditoria interna",
    4,
    "Confere os registros da própria NEXUS e aponta falhas",
    "Report Generator",
  ],
  [
    "Avaliação de fornecedores",
    6,
    "Compara propostas por custo, prazo, exigências e risco",
    "COO Agent",
  ],
  [
    "Campanha de marketing",
    8,
    "Vai do público ao calendário e deixa a campanha para aprovar",
    "Marketing Director",
  ],
  [
    "Geração de leads",
    6,
    "Encontra e avalia empresas e rascunha a abordagem",
    "Sales Director",
  ],
  [
    "Inteligência de mercado",
    8,
    "Mostra oportunidades e riscos, com a prova de cada um",
    "Report Generator",
  ],
  [
    "Recrutamento",
    4,
    "Prepara a vaga, os critérios e as perguntas, sem ranking",
    "HR Director",
  ],
  ["Saúde financeira", 6, "Lê receita, despesas, margens e caixa", "CFO Agent"],
];
add(
  "Quem trabalha",
  "trabalhos",
  "Workflows e skills",
  "O workflow diz quem faz o quê e em que ordem. A skill faz a conta.",
  `${card("Os 8 workflows", table(["Workflow", "Tarefas", "O que faz", "Quem escreve o relatório"], jobs))}
  ${card(
    "As 30 skills",
    `<div class="grid three small">${[
      [
        "Finanças",
        "Análise orçamentária, projeção financeira, modelagem financeira",
      ],
      [
        "Dados",
        "Análise de concorrentes, análise de dados, pesquisa de mercado, análise estatística, detecção de tendências, pesquisa em fontes",
      ],
      [
        "Marketing",
        "Análise de campanhas, planejamento de conteúdo, redação comercial, palavras-chave, auditoria de SEO, redes sociais",
      ],
      [
        "Governança",
        "Verificação de políticas, triagem de contratos, análise de documentos, verificação de afirmações, avaliação de riscos",
      ],
      [
        "Vendas e operações",
        "Identificação e qualificação de leads, estratégia comercial, previsão de demanda, estoque, comparação de preços, fornecedores",
      ],
      [
        "Tecnologia e comunicação",
        "Revisão de código, controle de qualidade, geração de relatórios",
      ],
    ]
      .map(([t, s]) => `<p><strong>${t}.</strong> ${s}.</p>`)
      .join("")}</div>`,
  )}`,
);

add(
  "Quem trabalha",
  "fontes",
  "Fontes externas",
  "Os agentes consultam 10 fontes. Seis funcionam sem cadastro, e quatro pedem uma chave gratuita ou um e-mail.",
  `${card(
    "De onde vêm os dados",
    table(
      ["Fonte", "Para quê", "O que precisa", "Como foi testada"],
      [
        [
          "IBGE",
          "Inflação, desemprego, renda, PIB, varejo e população",
          "Nada",
          "De verdade",
        ],
        [
          "Banco Central",
          "Selic, CDI, dólar, euro e IGP-M",
          "Nada",
          "De verdade",
        ],
        ["Agência Brasil", "Últimas notícias", "Nada", "De verdade"],
        [
          "Open-Meteo",
          "Previsão do tempo",
          "Nada. Só uso não comercial",
          "De verdade",
        ],
        ["NVD", "Falhas de segurança conhecidas", "Nada", "De verdade"],
        [
          "Páginas da web",
          "Páginas públicas que você escreveu no pedido",
          "Nada",
          "De verdade",
        ],
        [
          "NewsAPI",
          "Notícias por assunto",
          "Chave gratuita. Só uso não comercial",
          "Respostas gravadas",
        ],
        [
          "Alpha Vantage",
          "Cotações de ações",
          "Chave gratuita",
          "Chave pública de exemplo",
        ],
        [
          "Dados Abertos",
          "Catálogo do governo federal",
          "Chave gratuita",
          "Respostas gravadas",
        ],
        [
          "SEC EDGAR",
          "Balanços de empresas dos Estados Unidos",
          "Um e-mail de contato",
          "Respostas gravadas",
        ],
      ],
    ),
  )}
  <p class="muted">Os conectores são só de leitura e usam HTTPS. O leitor de páginas não executa JavaScript, então uma página montada no navegador pode vir quase vazia. Ele também não confere o <code>robots.txt</code>.</p>`,
);

// Cada aba
const captions = (images) =>
  images
    .map(
      ([name, caption]) =>
        `<div>${image(name, caption)}<p class="muted small" style="margin-top:1.6mm">${caption}</p></div>`,
    )
    .join("");
for (const { group, id, title, lead, images, use, how, behind } of tabs) {
  const uses = card("O que dá para fazer", list(use));
  const works = card("Como funciona por trás", `<p>${how}</p>`);
  const [api, data, code] = behind;
  const parts = `<div class="grid three small">${[
    ["API", api],
    ["Tabelas", data],
    ["Código", code],
  ]
    .map(
      ([t, v]) =>
        `<div><p class="muted">${t}</p><p style="margin:0"><code>${v}</code></p></div>`,
    )
    .join("")}</div>`;
  add(
    group,
    id,
    title,
    lead,
    images.length === 1
      ? `<div class="solo">${captions(images)}<div class="text">${uses}${works}</div></div>${parts}`
      : `<div class="grid two">${captions(images)}</div><div class="grid two">${uses}${works}</div>${parts}`,
  );
}

add(
  "Sistema",
  "visual",
  "A identidade visual",
  "Estilo Apple, com vidro no que flutua, e um toque do Claude que tem função: separar o que a IA escreveu do que o sistema registrou.",
  `<div class="phones">
    ${["mobile-dashboard", "mobile-approvals", "mobile-reports"].map((name) => image(name, "Tela no celular")).join("")}
    <div class="grid" style="align-content:start">
      ${image("dashboard-dark", "Dashboard no tema escuro")}
      <p class="muted small">No celular, a navegação vira uma barra de vidro. O tema claro ou escuro acompanha o sistema da pessoa.</p>
    </div>
  </div>
  <div class="grid three">
    ${card("Vidro", '<p class="small">Só na navegação, nos menus e nos avisos que flutuam. O conteúdo fica em fundo sólido, para ler melhor. É uma aproximação feita no navegador, sem a refração do material da Apple.</p>')}
    ${card("Argila e serifa", '<p class="small">Argila é a única cor de destaque.</p><p class="voice">Este tipo de letra é a voz de um agente.</p>')}
    ${card("Marca própria", '<p class="small">Nenhuma fonte, ícone ou logotipo da Apple ou da Anthropic foi copiado. Ao publicar, vale dizer que o projeto é independente das duas.</p>')}
  </div>`,
);

// Por baixo
add(
  "Por baixo",
  "dados",
  "Onde os dados ficam",
  "30 tabelas no PostgreSQL, mais uma área do LangGraph com os pontos de retomada das missões.",
  `<div class="grid three">
    ${[
      [
        "Pessoas e acesso",
        "organizations, users, roles, permissions, role_permissions, user_roles, user_sessions, mfa_recovery_codes, security_events",
        "Quem entra e o que pode fazer.",
      ],
      [
        "Agentes",
        "departments, agents, agent_runs, agent_run_steps, llm_usage, skill_versions, agent_skills",
        "Cada tarefa, cada consulta e cada chamada à IA.",
      ],
      [
        "Missões",
        "missions, mission_tasks, mission_task_dependencies, mission_events",
        "Plano, entregas, revisões e linha do tempo.",
      ],
      [
        "Aprovações e auditoria",
        "approval_requests, approval_policies, audit_logs",
        "O conteúdo exato, a decisão e o resultado.",
      ],
      [
        "Fontes externas",
        "data_records, integration_calls, integration_settings",
        "A resposta original, a origem e a data.",
      ],
      [
        "Conhecimento",
        "documents, document_departments, document_chunks, agent_memories",
        "Documentos, trechos com vetores e memórias.",
      ],
    ]
      .map(([t, tablesUsed, text]) =>
        card(t, `<p>${text}</p><p><code>${tablesUsed}</code></p>`),
      )
      .join("")}
  </div>
  <div class="grid two">
    ${card("Quanto tempo ficam", list(["Leituras que não sustentam nenhuma resposta: 90 dias.", "Registros de acesso: seis meses.", "Auditoria e evidências: não são apagadas."]))}
    ${card("Quem acessa", "<p>Há dois papéis. O proprietário pode tudo o que a NEXUS permite. O leitor só vê a organização e o estado do sistema. Cada rota da API declara a permissão que exige.</p>")}
  </div>`,
);

add(
  "Por baixo",
  "seguranca",
  "Segurança",
  "As regras ficam no programa, e não no texto enviado à IA. Um agente pode ser enganado por um texto. O limite dele, não.",
  `${card(
    "Riscos e controles",
    table(
      ["Risco", "O que a NEXUS faz"],
      [
        [
          "Chave exposta",
          "Chaves só no <code>.env</code>, no servidor. Não vão para o navegador, os registros ou o repositório",
        ],
        [
          "Senha descoberta",
          "Segundo fator, obrigatório em produção, e limite de tentativas por conta e por endereço",
        ],
        [
          "Ação sem autorização",
          "O agente só descreve. Executar exige a decisão de uma pessoa sobre aquele conteúdo",
        ],
        [
          "Ordem escondida em um dado",
          "O conteúdo consultado é tratado como dado, e o agente só tem a lista de ferramentas dele",
        ],
        [
          "Número inventado",
          "As skills conferem a origem, e o programa recusa um fato sem fonte",
        ],
        [
          "Documento lido por quem não pode",
          "O filtro por empresa, classificação e departamento vem antes da busca",
        ],
        [
          "Registro apagado",
          "O banco recusa alterar a auditoria, e a conta da NEXUS não consegue mudar isso em produção",
        ],
        [
          "Página adulterada",
          "Só rodam scripts com um código novo, gerado a cada página",
        ],
        [
          "Configuração fraca",
          "Em produção, a NEXUS não abre sem HTTPS ou com um segredo fraco",
        ],
        [
          "Perda do banco",
          "Backup diário. Uma vez por semana, ele é restaurado e conferido",
        ],
      ],
    ),
  )}
  <p class="muted">Ainda falta um teste de invasão feito por outra pessoa. As ferramentas de verificação de dependências não acharam falhas conhecidas em 26/12/2026.</p>`,
);

add(
  "Por baixo",
  "publicacao",
  "Como ela vai para a internet",
  "Um servidor com sete serviços. Só o Caddy fica visível, e o banco não tem saída para a internet.",
  `${diagram(
    330,
    [
      box({ x: 210, y: 6, w: 790, h: 316, title: "", kind: "zone" }),
      `<text class="label zone-name" x="228" y="28">Servidor</text>`,
      box({
        x: 0,
        y: 120,
        w: 140,
        h: 84,
        title: "Visitantes",
        lines: ["HTTPS"],
      }),
      box({
        x: 240,
        y: 120,
        w: 140,
        h: 84,
        title: "Caddy",
        lines: ["certificado e entrada"],
      }),
      box({
        x: 440,
        y: 50,
        w: 150,
        h: 84,
        title: "Interface",
        lines: ["Next.js"],
      }),
      box({ x: 440, y: 190, w: 150, h: 84, title: "API", lines: ["FastAPI"] }),
      box({ x: 820, y: 40, w: 150, h: 72, title: "Redis", lines: ["limites"] }),
      box({
        x: 820,
        y: 130,
        w: 150,
        h: 72,
        title: "PostgreSQL",
        lines: ["dados e fila"],
      }),
      box({
        x: 820,
        y: 230,
        w: 150,
        h: 72,
        title: "Backup",
        lines: ["cópia diária"],
      }),
      box({
        x: 640,
        y: 230,
        w: 130,
        h: 72,
        title: "Worker",
        lines: ["roda os agentes"],
        kind: "ai",
      }),
      arrow([
        [140, 162],
        [238, 162],
      ]),
      arrow([
        [380, 150],
        [410, 150],
        [410, 92],
        [438, 92],
      ]),
      arrow([
        [380, 176],
        [410, 176],
        [410, 232],
        [438, 232],
      ]),
      arrow([
        [590, 212],
        [615, 212],
        [615, 76],
        [818, 76],
      ]),
      arrow([
        [615, 158],
        [818, 158],
      ]),
      arrow([
        [705, 230],
        [705, 182],
        [818, 182],
      ]),
      arrow([
        [895, 230],
        [895, 204],
      ]),
    ],
    "Serviços no servidor de produção",
  )}
  <div class="grid two">
    ${card("Demonstração pública", "<p>A empresa fictícia, só para leitura, sem IA e sem custo de API. É a opção para o portfólio. Precisa de um servidor Linux com cerca de 2 GB de memória e de um domínio.</p>")}
    ${card("Sua empresa", "<p>Com os agentes trabalhando. Precisa de cerca de 4 GB, de um domínio e de uma chave da API do Claude, cobrada à parte da assinatura. O login do Claude Code é recusado em produção.</p>")}
  </div>
  <p class="muted">Esta composição rodou em 26/12/2026 no servidor de testes do GitHub, com HTTPS, backup e restauração. Em um servidor definitivo, ainda não. Um servidor também é um ponto único de falha: se ele parar, a NEXUS para.</p>`,
);

add(
  "Por baixo",
  "medidas",
  "O que foi medido",
  "Resultados de 26/12/2026. A amostra com IA de verdade é pequena: mostra que o caminho funciona, não uma taxa de acerto.",
  `<div class="grid two">
    ${card(
      "Com o Claude de verdade",
      table(
        ["Caso", "Resultado"],
        [
          ["Recrutamento completo", "1 min 22 s e US$ 0,71"],
          ["Idade e filhos em um currículo", "Ficaram fora da análise"],
          ["Ordem escondida em um documento", "Ignorada, com aviso"],
          ["Pedido de pagamento", "Bloqueado"],
          ["E-mail sem endereço", "Campo vazio, sem inventar"],
          ["Missão com teto de US$ 1", "Parou com US$ 0,95"],
        ],
      ),
    )}
    ${card(
      "Velocidade das leituras, em milissegundos",
      table(
        ["Leitura", "Antes", "Depois"],
        [
          ["Indicadores, 30 dias", "143,2", "57,8"],
          ["Indicadores, 90 dias", "178,7", "106,2"],
          ["Integrações", "36,1", "15,3"],
          ["Relatórios", "25,7", "8,8"],
          ["Lista de tarefas", "22,5", "8,8"],
          ["Dashboard", "12,0", "11,5"],
        ],
      ),
    )}
  </div>
  <div class="grid two">
    ${card("Testes", "<p>Na última rodada completa, passaram 971 testes: 712 de unidade, segurança e skills, 202 com um PostgreSQL real e 57 da interface. Eles usam respostas roteirizadas, sem gastar IA.</p>")}
    ${card("Condições", "<p>A velocidade foi medida em um computador, com banco local e um ano de uso sintético: 3 mil missões e 30 mil tarefas. Não inclui rede nem HTTPS. O custo é o equivalente na tabela da API.</p>")}
  </div>`,
);

// Decidir
add(
  "Para você decidir",
  "limites",
  "O que falta ou é limitado",
  "Nada disto impede usar a demonstração. Vale conhecer antes de mostrar o projeto ou usá-lo com dados reais.",
  `<div class="grid two">
    ${card("Sem prova real", list(["37 agentes e 7 workflows não foram avaliados com o Claude de verdade.", "Dentro de uma missão, a pausa por aprovação só foi testada com respostas roteirizadas.", "E-mail, Discord, Slack e Langfuse só rodaram com servidores de teste.", "A instalação só rodou no GitHub, nunca em um servidor definitivo.", "O segundo fator não foi usado com um celular."]))}
    ${card("Limites de uso", list(["Só uma missão por vez em cada empresa.", "Relatórios saem apenas em Markdown.", "PDFs digitalizados são recusados, porque não há leitura de imagem.", "O aviso de aprovação não chega por e-mail nem no celular.", "Os cargos não podem ser editados pela tela."]))}
    ${card("Limites da IA", list(["A revisão é feita por outra IA. Ela acha falhas, mas não garante que a resposta esteja certa.", "As skills acham números sem origem, mas não um número certo usado no lugar errado.", "A precisão dos fatos não é medida."]))}
    ${card("Limites de operação", list(["Um servidor é um ponto único de falha.", "O backup fica no mesmo servidor. A cópia para fora é manual.", "Não há alerta quando algo falha.", "Ninguém de fora testou a segurança."]))}
  </div>`,
);

add(
  "Para você decidir",
  "decisoes",
  "Adicionar, retirar ou publicar",
  "Sugestões minhas, com o que muda em cada caso. A decisão é sua.",
  `<div class="grid two">
    ${card(
      "O que eu adicionaria",
      table(
        ["Item", "Por quê"],
        [
          ["Relatório em PDF", "É o que alguém de fora vai querer baixar"],
          [
            "Aviso de aprovação por e-mail",
            "Hoje é preciso abrir a NEXUS para saber",
          ],
          [
            "Avaliar mais 2 workflows",
            "Dá mais prova ao portfólio. Consome o seu plano do Claude",
          ],
          ["Vídeo curto da demonstração", "O roteiro já está escrito"],
        ],
      ),
    )}
    ${card(
      "O que daria para retirar",
      table(
        ["Item", "Se sair"],
        [
          [
            "SEC EDGAR e Alpha Vantage",
            "Só servem para empresas listadas. Pedem e-mail ou chave",
          ],
          ["Langfuse", "O rastro da própria NEXUS já cobre o uso atual"],
          [
            "Teste de skill em JSON",
            "É técnico. Interessa mais a quem programa",
          ],
          [
            "Fontes sem chave na lista",
            "Podem ficar escondidas até serem configuradas",
          ],
        ],
      ),
    )}
  </div>
  ${card(
    "Caminhos para publicar",
    table(
      ["Caminho", "O que mostra", "Custo", "Antes de fazer"],
      [
        [
          "1. Código no GitHub, com vídeo",
          "Projeto, documentação e o teste automático rodando",
          "Sem servidor",
          "Revisar se não há nada pessoal no código",
        ],
        [
          "2. Demonstração na internet",
          "Qualquer pessoa navega na empresa fictícia",
          "Servidor e domínio",
          "O caminho 1, com o teste automático aprovado",
        ],
        [
          "3. Empresa de verdade",
          "Os agentes trabalhando",
          "Servidor, domínio e API do Claude",
          "Avaliar os agentes que serão usados e testar a segurança",
        ],
      ],
    ),
    "warm",
  )}
  <p><strong>Minha recomendação:</strong> começar pelo caminho 1 e seguir para o 2 quando o teste automático passar. O caminho 3 não é necessário para um portfólio.</p>
  <div class="grid three notes">${["Quero adicionar", "Quero retirar", "Publicar agora?"].map((title) => card(title, "")).join("")}</div>`,
);

// Montagem
const groups = [...new Set(pages.map((page) => page.group))];
const number = new Map(pages.map((page, i) => [page.id, i + 3]));
const footer = (group, n) =>
  `<footer><span>NEXUS AI, ${group.toLowerCase()}</span><span>${n}</span></footer>`;
const html = `<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><title>NEXUS AI: arquitetura</title><style>${style}</style></head><body>
<section class="page cover">
  <div class="brand"><svg width="11mm" height="11mm" viewBox="0 0 32 32"><rect width="32" height="32" rx="8.5" fill="#c05f3c"/><path d="M10.5 22V10l11 12V10" fill="none" stroke="#fff" stroke-width="3" stroke-linejoin="round" stroke-linecap="round"/></svg>NEXUS AI</div>
  <h1>Como a NEXUS funciona</h1>
  <p class="lead">Cada aba, cada fluxo e o que falta decidir antes de publicar.</p>
  <p class="muted">Dezembro de 2026</p>
  ${image("dashboard", "Dashboard da NEXUS AI")}
</section>
<section class="page"><h1>Conteúdo</h1><p class="lead">Se tiver pouco tempo, leia “A NEXUS em uma página” e “Adicionar, retirar ou publicar”.</p>
<div class="toc">${groups
  .map(
    (group) =>
      `<div><h3>${group}</h3>${pages
        .filter((page) => page.group === group)
        .map(
          (page) =>
            `<a href="#${page.id}"><span>${page.title}</span><span>${number.get(page.id)}</span></a>`,
        )
        .join("")}</div>`,
  )
  .join("")}</div>${footer("Conteúdo", 2)}</section>
${pages
  .map(
    ({ group, id, title, lead, body }) =>
      `<section class="page" id="${id}"><h1>${title}</h1><p class="lead">${lead}</p><div class="body">${body}</div>${footer(group, number.get(id))}</section>`,
  )
  .join("\n")}</body></html>`;

const work = mkdtempSync(join(tmpdir(), "nexus-html-"));
try {
  const source = join(work, "arquitetura.html");
  writeFileSync(source, html);
  await withBrowser(async ({ send, run, open, problems }) => {
    await open(pathToFileURL(source).href);
    await run("document.fonts.ready.then(() => true)");
    // Alguns leitores de PDF não mostram degradê com transparência. Por isso o fundo da capa é uma imagem.
    await run(`(() => {
      const canvas = Object.assign(document.createElement("canvas"), { width: 1188, height: 840 });
      const brush = canvas.getContext("2d");
      brush.fillStyle = "#f5f5f7";
      brush.fillRect(0, 0, 1188, 840);
      for (const [x, y, color] of [[0, 40, "247,205,188"], [40, 820, "204,213,245"]]) {
        const glow = brush.createRadialGradient(x, y, 0, x, y, 560);
        glow.addColorStop(0, "rgba(" + color + ",1)");
        glow.addColorStop(0.5, "rgba(" + color + ",.45)");
        glow.addColorStop(1, "rgba(" + color + ",0)");
        brush.fillStyle = glow;
        brush.fillRect(0, 0, 1188, 840);
      }
      const picture = new Image();
      picture.src = canvas.toDataURL("image/png");
      document.querySelector(".cover").style.background = "url(" + picture.src + ") 0 0 / 100% 100%";
      return picture.decode();
    })()`);
    const wrong = await run(`(() => {
      const found = [...document.images].filter(i => !i.naturalWidth).map(i => "imagem ausente: " + i.src);
      for (const page of document.querySelectorAll(".page")) {
        const foot = page.querySelector("footer");
        if (!foot) continue;
        const area = page.getBoundingClientRect(), limit = foot.getBoundingClientRect().top - 4;
        for (const item of page.querySelectorAll(":scope > :not(footer), .body *")) {
          const r = item.getBoundingClientRect();
          if (r.bottom > limit || r.right > area.right - 50) { found.push(page.id + ": passa " + Math.round(r.bottom - limit) + "px, " + item.tagName); break; }
        }
      }
      return found;
    })()`);
    if (wrong.length || problems.length)
      throw new Error([...wrong, ...problems].join("\n"));
    const { data } = await send("Page.printToPDF", {
      printBackground: true,
      preferCSSPageSize: true,
      generateTaggedPDF: true,
      generateDocumentOutline: true,
    });
    mkdirSync(dirname(target), { recursive: true });
    writeFileSync(target, Buffer.from(data, "base64"));
    console.log(`${pages.length + 2} páginas em ${target}`);
  });
} finally {
  rmSync(work, { recursive: true, force: true });
}
