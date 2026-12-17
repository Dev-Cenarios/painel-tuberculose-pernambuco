<p align="center">
  <img src="assets/cenarios_logo.webp" alt="Cenários+" height="72">
</p>

<h1 align="center">Painel de Monitoramento da Tuberculose · Pernambuco</h1>

<p align="center">
  Vigilância da tuberculose nos <b>185 municípios</b> de Pernambuco, por <b>região</b> e <b>macrorregião de saúde</b>,<br>
  com os indicadores do Boletim Epidemiológico do Ministério da Saúde.
</p>

<p align="center">
  <a href="https://painel.cenarios.unb.br/cenarios/tbpe/"><img src="https://img.shields.io/badge/%E2%96%B6%20Ver%20o%20painel%20no%20ar-0092C3?style=for-the-badge" alt="Ver o painel no ar"></a>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/eixo-Tuberculose-CA6F43" alt="Eixo Tuberculose">
  <img src="https://img.shields.io/badge/dados-2010%E2%80%932025-0092C3" alt="Dados de 2010 a 2025">
  <img src="https://img.shields.io/badge/Python-3.13-0092C3?logo=python&logoColor=white" alt="Python 3.13">
  <img src="https://img.shields.io/badge/Streamlit-1.61-0092C3?logo=streamlit&logoColor=white" alt="Streamlit 1.61">
  <img src="https://img.shields.io/badge/entrega-Docker-0092C3?logo=docker&logoColor=white" alt="Entrega em Docker">
  <a href="https://github.com/Dev-Cenarios/painel-tuberculose-pernambuco/actions/workflows/ci.yml"><img src="https://github.com/Dev-Cenarios/painel-tuberculose-pernambuco/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
</p>

<p align="center">
  <a href="https://painel.cenarios.unb.br/cenarios/tbpe/"><img src="docs/img/painel.webp" alt="Tela do painel em 2024: oito indicadores do Boletim, mapa de incidência por município e canal endêmico" width="100%"></a>
</p>

Este repositório guarda o painel que a equipe do Cenários+ montou para
acompanhar a tuberculose em Pernambuco. Ele mostra, para o estado, para as 4
macrorregiões, para as 12 regiões de saúde e para cada um dos 185 municípios,
os indicadores que o Ministério da Saúde publica no Boletim Epidemiológico de
Tuberculose: incidência, mortalidade, cura, interrupção do tratamento,
encerramento no prazo, testagem de HIV, tratamento antirretroviral e exame de
contatos. É pensado para a Secretaria Estadual de Saúde e para as equipes de
vigilância dos municípios.

---

## Sobre o Projeto

O Programa Cenários, coordenado pelo Prof. Dr. Walter Massa Ramalho da
Universidade de Brasília (UnB), é uma iniciativa científica e tecnológica que
reúne pesquisadores, gestores de saúde e parceiros nacionais e internacionais
para desenvolver soluções inovadoras no enfrentamento de doenças determinadas
socialmente. Atualmente, o programa é composto por dois grandes eixos de
pesquisa:

### 1. Hanseníase – Modelagem de Cenários de Risco
Cenários Hanseníase tem como objetivo identificar áreas de risco e cadeias
invisíveis de transmissão da hanseníase no Brasil, com foco especial nas
regiões metropolitanas de Brasília (DF), Recife (PE), Palmas (TO) e demais
capitais. A proposta integra inteligência artificial generativa,
georreferenciamento por setores censitários e rastreamento de contatos. Os
resultados incluem um dashboard nacional, algoritmos de análise espacial e
temporal, e relatórios técnicos para subsidiar ações estratégicas do SUS,
com foco na redução de desigualdades e modernização da vigilância.

### 2. Tuberculose – Cenários de Risco e Determinantes Sociais
Cenários TB visa apoiar a eliminação da tuberculose como problema de saúde
pública no Brasil e em países lusófonos africanos e latino-americanos. A
pesquisa combina modelagem epidemiológica, vinculação de bases de dados
(linkage) e estratificação de cenários para avaliar a situação dos
municípios e orientar ações prioritárias. Entre as entregas previstas estão
toolkits com árvores de decisão e IA, dashboards interativos, matrizes de
indicadores e metodologias de microplanejamento integradas à atenção
primária. Também serão promovidas parcerias com municípios e capacitações
para gestores de saúde.

Este painel, o **painel-tuberculose-pernambuco**, é uma das entregas do eixo Tuberculose, com foco no monitoramento dos indicadores do Boletim por município, região e macrorregião de saúde de Pernambuco.

[Saiba mais sobre o projeto!](https://cenarios.unb.br/tuberculose-cenarios-de-risco-e-determinantes-sociais/)

### Abordagem Comum
Ambos os projetos compartilham princípios e tecnologias:

* Uso de dados sociais, econômicos e epidemiológicos para subsidiar decisões.
* Georreferenciamento de casos para detalhamento espacial.
* Análise temporal para identificar tendências e rupturas.
* Ferramentas digitais abertas para garantir transparência e replicabilidade.
* Interação com gestores e oficinas de validação para alinhar resultados às
  necessidades locais.

Essa atuação integrada fortalece o SUS, promove equidade em saúde e
posiciona o Brasil na vanguarda da aplicação de ciência de dados e
inteligência artificial em saúde pública.

---

## Sumário

1. [Funcionalidades](#1-funcionalidades)
2. [Estrutura do projeto](#2-estrutura-do-projeto)
3. [Fonte de dados](#3-fonte-de-dados)
4. [Tecnologias e pré-requisitos](#4-tecnologias-e-pré-requisitos)
5. [Instalação](#5-instalação)
6. [Troubleshooting](#6-troubleshooting)
7. [Desenvolvedores](#7-desenvolvedores)

---

## 1. Funcionalidades

| | O que faz |
|---|---|
| **Oito indicadores do Boletim** | Cards com o valor do ano, a variação contra o ano anterior e uma minissérie. Cura e interrupção usam a coorte fechada; no ano em curso o card avisa que os tratamentos ainda não terminaram. ([metodologia](docs/metodologia.md)) |
| **Frase de leitura rápida** | Uma linha no topo resume o ano do território aberto: casos novos, incidência, comparação com o ano anterior e a cura frente à meta de 85%. |
| **Mapa em três níveis** | Municípios, regiões de saúde ou macrorregiões. Quatro métricas (incidência, casos novos, mortalidade, cura) e três escalas de cor: escala fixa com nome em cada faixa, quebras naturais e quintis. Fernando de Noronha aparece num quadro à parte. ([como funciona o clique](docs/mapa-clique.md)) |
| **Busca e trilha** | Busca por nome do município e a trilha Pernambuco › macrorregião › região › município, que volta um nível com um clique. |
| **Aba Município** | Posição do município entre os 185, gráfico de teia contra o estado e a série do município ao lado da de Pernambuco. |
| **Evolução temporal** | Canal endêmico com os cinco anos anteriores e epicurva por mês. |
| **Desfechos** | Caminho dos casos novos (diagrama de Sankey) e cura por ano com as metas. |
| **Ranking e pirâmide etária** | Ranking de municípios e a distribuição por sexo e idade. |
| **Tópicos de interesse** | Situação de encerramento, forma clínica, coinfecção HIV, tipo de entrada, raça/cor, agravos e populações especiais (situação de rua, privados de liberdade, profissionais de saúde). |
| **Link que guarda a tela** | Ano, métrica, nível e município ficam no endereço: o link copiado abre a mesma visão. |
| **Tema claro e escuro, e celular** | Claro por padrão, escuro num botão; o layout se ajusta a telas pequenas. |

---

## 2. Estrutura do projeto

```text
painel-tuberculose-pernambuco/
├── app.py                  # ponto de entrada: a página do painel
├── src/
│   ├── data/               # leitura e cálculo: indicadores, mapa, canal, tópicos
│   ├── doencas/            # configuração da tuberculose: cores, rótulos, faixas do mapa
│   ├── theme/              # identidade visual: cartões, faixa do título, tema
│   └── estado.py           # navegação estado › macrorregião › região › município
├── scripts/                # extração dos indicadores e preparo da geometria
├── tests/                  # testes automatizados, incluindo conferência contra o Boletim
├── docs/                   # metodologia, contrato de dados, clique no mapa, desempenho
├── assets/                 # logo, bandeira e imagem de prévia
├── vendor/                 # cenarios-core, núcleo comum dos painéis (mapa e gráficos)
├── Dockerfile              # imagem do painel
└── docker-compose.yml      # subir com um comando
```

---

## 3. Fonte de dados

| Fonte | O que entra | Granularidade |
|---|---|---|
| **SINAN** (Sistema de Informação de Agravos de Notificação) | Casos novos de tuberculose por município de residência, nas definições do Boletim | município, ano e mês |
| **SIM** (Sistema de Informações sobre Mortalidade) | Óbitos por tuberculose | município, ano |
| **IBGE** | População residente | município, ano |
| **Secretaria Estadual de Saúde** | Divisão em regiões e macrorregiões de saúde | município |

- **Período:** 2010 a 2025. Os indicadores de desfecho vão até 2024, o último ano com tratamentos concluídos, e a mortalidade acompanha o que o SIM já fechou.
- **Régua:** os números seguem o Boletim Epidemiológico de Tuberculose do Ministério da Saúde; a conta de cada indicador está em [`docs/metodologia.md`](docs/metodologia.md) e o formato dos dados em [`docs/contrato-dados.md`](docs/contrato-dados.md).
- **Privacidade (LGPD):** o painel só lê dado agregado por município. Nenhum dado nominal entra no repositório nem na imagem.

---

## 4. Tecnologias e pré-requisitos

| Camada | Tecnologia |
|---|---|
| Linguagem | Python 3.13 |
| Aplicação | Streamlit 1.61 |
| Dados | DuckDB 1.5 sobre Parquet, pandas 3.0, GeoPandas 1.1 |
| Mapa e gráficos | deck.gl (pydeck 0.9) e ECharts, via [cenarios-core](vendor/) 0.24 |
| Entrega | Docker, com `HEALTHCHECK` |

**Para rodar:** Python 3.13 ou Docker, e a extração de dados (ver seção 3).
Gerar a extração exige acesso à base do projeto.

---

## 5. Instalação

### Rodar para desenvolvimento

```bash
git clone https://github.com/Dev-Cenarios/painel-tuberculose-pernambuco.git
cd painel-tuberculose-pernambuco
python -m venv .venv
source .venv/bin/activate        # no Windows: .venv\Scripts\activate
pip install -r requirements.lock.txt
streamlit run app.py             # abre em http://localhost:8501
pytest                           # testes; os que dependem de dados são pulados sem eles
```

Os dados ficam em `data/`, fora do git. Se estiverem em outra pasta, aponte
para ela com a variável `SINAN_DATA_DIR`.

### Subir com Docker

```bash
cp .env.exemplo .env             # ajuste porta e subcaminho
docker compose up -d --build
```

Atrás de um proxy, o Streamlit precisa de WebSocket no nginx:

```nginx
location /cenarios/tbpe/ {
    proxy_pass http://127.0.0.1:8080/cenarios/tbpe/;
    proxy_http_version 1.1;
    proxy_set_header Upgrade $http_upgrade;
    proxy_set_header Connection "upgrade";
    proxy_set_header Host $host;
    proxy_read_timeout 86400;
}
```

---

## 6. Troubleshooting

| Sintoma | Causa provável | O que fazer |
|---|---|---|
| A página abre e fica em branco atrás do proxy | o `location` do nginx não repassa WebSocket | use o bloco da seção 5, com `Upgrade` e `Connection` |
| Painel abre na raiz, mas não no subcaminho | `BASE_URL_PATH` diferente do caminho do proxy | use o mesmo caminho nos dois, sem barra no começo nem no fim |
| Os cards aparecem vazios | a pasta de dados não foi encontrada | confira `data/` ou a variável `SINAN_DATA_DIR` |
| Mudou código em `src/` e nada mudou na tela | o Streamlit não recarrega módulos importados | reinicie o `streamlit run` |

---

## 7. Desenvolvedores

| Nome | Papel | Contato |
|---|---|---|
| Matheus Cardoso | desenvolvimento do painel | *a confirmar* |

---

<p align="center">
  <img src="assets/cenarios_logo.webp" alt="Cenários+" height="36"><br>
  <sub>
    Programa Cenários · Universidade de Brasília<br>
    <a href="https://painel.cenarios.unb.br/">Todos os painéis</a> ·
    <a href="https://cenarios.unb.br/">cenarios.unb.br</a> ·
    Licença MIT · <a href="CITATION.cff">Como citar</a>
  </sub>
</p>
